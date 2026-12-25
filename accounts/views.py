"""
accounts 视图模块。

提供用户认证、用户信息管理和乘客管理相关的 API 视图。
"""
import base64
import csv
import io
import logging

from django.contrib.auth import authenticate, logout
from django.db import transaction
from django.utils import timezone
from django.core.files.base import ContentFile
from django.http import HttpResponse
from rest_framework import (
    filters as drf_filters,
    generics,
    permissions,
    status,
    viewsets,
)
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import PassengerFilter
from .authentication import issue_session, revoke_all
from .models import LoginSession, Passenger, User
from .permissions import IsAdminUser, IsOwnerOrAdmin, IsPassengerOwnerOrAdmin, is_app_admin
from .serializers import (
    AdminUserSerializer,
    PassengerSerializer,
    ProfileSerializer,
    PasswordChangeSerializer,
    UserRegistrationSerializer,
    UserSerializer,
    UserUpdateSerializer,
)

logger = logging.getLogger(__name__)


class UserRegistrationView(generics.CreateAPIView):
    """用户注册视图。"""

    queryset = User.objects.all()
    serializer_class = UserRegistrationSerializer
    permission_classes = [permissions.AllowAny]


class UserLoginView(APIView):
    """用户登录视图，支持用户名或邮箱登录。"""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request):
        """处理用户登录请求，支持用户名或邮箱。"""
        username_or_email = request.data.get('username')
        password = request.data.get('password')

        if not username_or_email or not password:
            return Response(
                {"error": "请输入用户名/邮箱和密码"},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 尝试通过用户名认证
        user = authenticate(username=username_or_email, password=password)
        
        # 如果用户名认证失败，尝试通过邮箱查找用户
        if user is None and '@' in username_or_email:
            try:
                user_by_email = User.objects.get(email__iexact=username_or_email)
                user = authenticate(username=user_by_email.username, password=password)
            except User.MultipleObjectsReturned:
                return Response({'error': '此邮箱关联多个账号，请使用用户名登录'},
                                status=status.HTTP_400_BAD_REQUEST)
            except User.DoesNotExist:
                user = None

        if user:
            if not user.is_active:
                return Response(
                    {"error": "账户已被禁用，请联系管理员"},
                    status=status.HTTP_400_BAD_REQUEST
                )
            remember = request.data.get('remember') in (True, 'true', '1')
            token, expiry = issue_session(user, request, remember)
            serializer = UserSerializer(user, context={'request': request})
            return Response({
                'token': token, 'expires_at': expiry,
                'user': serializer.data
            })
        return Response(
            {"error": "用户名/邮箱或密码不正确"},
            status=status.HTTP_400_BAD_REQUEST
        )


class UserLogoutView(APIView):
    """用户登出视图。"""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        if isinstance(request.auth, (LoginSession, Token)):
            request.auth.delete()
        elif request.user.is_authenticated:
            logout(request)
        return Response({'success': '成功登出'})


class LoginSessionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        sessions = request.user.login_sessions.filter(expires_at__gt=timezone.now())
        current = request.auth.pk if isinstance(request.auth, LoginSession) else None
        return Response({
            'sessions': [
                {**row, 'current': row['id'] == current}
                for row in sessions.values('id', 'device', 'created_at', 'last_seen_at', 'expires_at')
            ],
            'legacy': isinstance(request.auth, Token),
        })

    @transaction.atomic
    def delete(self, request, pk=None):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        sessions = user.login_sessions.all()
        if isinstance(request.auth, LoginSession):
            sessions = sessions.exclude(pk=request.auth.pk)
        if pk is not None:
            deleted, _ = sessions.filter(pk=pk).delete()
            if not deleted:
                return Response({'detail': '该登录记录已失效或属于当前登录'}, status=404)
        else:
            sessions.delete()
            if not isinstance(request.auth, Token):
                Token.objects.filter(user=user).delete()
        return Response(status=204)


class UserProfileView(generics.RetrieveUpdateAPIView):
    """用户个人信息视图。"""

    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrAdmin]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        """获取当前登录用户。"""
        return self.request.user

    def get_serializer_context(self):
        """获取序列化器上下文。"""
        context = super().get_serializer_context()
        context.update({"request": self.request})
        return context


class UserProfileUpdateView(generics.UpdateAPIView):
    """用户信息更新视图。"""

    serializer_class = UserUpdateSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrAdmin]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        """获取当前登录用户。"""
        return self.request.user

    def update(self, request, *args, **kwargs):
        """更新用户信息，支持 base64 编码的头像上传。"""
        partial = kwargs.pop('partial', False)
        instance = self.get_object()

        data_for_serializer = request.data.copy()
        avatar = request.data.get('avatar')
        if isinstance(avatar, str) and avatar.startswith('data:image/'):
            try:
                header, encoded = avatar.split(';base64,', 1)
                extension = header.split('/', 1)[1].lower()
                if extension not in ('png', 'jpg', 'jpeg', 'gif', 'webp'):
                    raise ValueError
                content = base64.b64decode(encoded, validate=True)
            except ValueError as exc:
                raise ValidationError({'avatar': '头像格式无效'}) from exc
            data_for_serializer['avatar'] = ContentFile(content, name=f'avatar_{instance.pk}.{extension}')
        elif isinstance(avatar, str):
            # 表单可能原样提交当前头像 URL。
            data_for_serializer.pop('avatar', None)

        serializer = self.get_serializer(
            instance, data=data_for_serializer, partial=partial
        )
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        if getattr(instance, '_prefetched_objects_cache', None):
            instance._prefetched_objects_cache = {}

        return Response(
            UserSerializer(instance, context={'request': request}).data
        )


class ChangePasswordView(generics.UpdateAPIView):
    """密码修改视图。"""

    serializer_class = PasswordChangeSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        """获取当前登录用户。"""
        return self.request.user

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if not user.check_password(serializer.validated_data['old_password']):
            raise ValidationError({'old_password': ['旧密码不正确']})
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        revoke_all(user)
        return Response({'message': '密码修改成功，请重新登录'})


class PassengerViewSet(viewsets.ModelViewSet):
    """乘客信息视图集。"""

    serializer_class = PassengerSerializer
    permission_classes = [IsAuthenticated, IsPassengerOwnerOrAdmin]
    filter_backends = [drf_filters.SearchFilter]
    filterset_class = PassengerFilter
    search_fields = ['name', 'id_card', 'passport_number']

    def get_queryset(self):
        """获取乘客查询集，管理员可查看所有，普通用户只能查看自己的。"""
        user = self.request.user
        if is_app_admin(user) and self.request.query_params.get('mine') != '1':
            return Passenger.objects.order_by('pk')
        return Passenger.objects.filter(user=user).order_by('pk')

    def perform_create(self, serializer):
        """创建乘客时自动关联当前用户。"""
        serializer.save(user=self.request.user)

    @action(detail=False, methods=['get'], permission_classes=[IsAdminUser])
    def export_csv(self, request):
        """导出乘客信息为 CSV 文件。"""
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="passengers.csv"'
        writer = csv.writer(response)
        writer.writerow([
            'id', 'user', 'name', 'id_card', 'passport_number',
            'gender', 'birth_date', 'created_at', 'updated_at'
        ])
        for p in self.get_queryset():
            writer.writerow([
                p.id, p.user.id, p.name, p.id_card, p.passport_number,
                p.gender, p.birth_date, p.created_at, p.updated_at
            ])
        return response

    @action(detail=False, methods=['post'], permission_classes=[IsAdminUser])
    def import_csv(self, request):
        """从 CSV 文件导入乘客信息。"""
        file = request.FILES.get('file')
        if not file:
            return Response(
                {'detail': '请上传 CSV 文件'},
                status=status.HTTP_400_BAD_REQUEST
            )

        decoded = file.read().decode('utf-8')
        reader = csv.DictReader(io.StringIO(decoded))
        created = 0
        updated = 0

        for row in reader:
            try:
                user = User.objects.get(id=row['user'])
            except User.DoesNotExist:
                logger.warning(f"User with id {row['user']} does not exist")
                continue
            except ValueError:
                logger.error(f"Invalid user id format: {row['user']}")
                continue

            _, created_flag = Passenger.objects.update_or_create(
                id_card=row['id_card'],
                defaults={
                    'user': user,
                    'name': row['name'],
                    'passport_number': row['passport_number'],
                    'gender': row['gender'],
                    'birth_date': row['birth_date'],
                }
            )
            if created_flag:
                created += 1
            else:
                updated += 1

        return Response({'created': created, 'updated': updated})


class UserManagementViewSet(viewsets.ModelViewSet):
    """用户管理视图集（仅限管理员）。"""

    queryset = User.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsAuthenticated, IsAdminUser]

    def perform_destroy(self, instance):
        if not self.get_serializer(instance).get_can_edit(instance):
            raise PermissionDenied('不能删除本人或受保护的管理账号')
        if instance.orders.exists():
            raise ValidationError('该用户有历史订单，请改为停用账号')
        instance.delete()

    def get_serializer_context(self):
        """获取序列化器上下文。"""
        context = super().get_serializer_context()
        context.update({"request": self.request})
        return context

    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """获取用户统计信息。"""
        total_users = User.objects.count()
        active_users = User.objects.filter(is_active=True).count()
        admin_users = User.objects.filter(role='admin').count()

        return Response({
            'total_users': total_users,
            'active_users': active_users,
            'admin_users': admin_users
        })
