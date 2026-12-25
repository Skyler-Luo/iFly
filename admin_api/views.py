from rest_framework import viewsets, status, filters, serializers
from payments.services import cancel_order, change_order_status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAdminUser as IsStaffUser
from django.db import transaction
from accounts.permissions import IsAdminUser
from accounts.views import UserManagementViewSet
from core.utils import mask_id_number
from core.pagination import ClientPageNumberPagination
from flight.pricing import AIRPORT_FEE, FUEL_FEE, CABIN_MULTIPLIERS
from flight.views import FlightWriteMixin
from notifications.models import Notification
from notifications.services import create_notification
from django_filters.rest_framework import DjangoFilterBackend
from flight.models import Flight
from accounts.models import User
from booking.models import Order, Ticket
from flight.serializers import FareSerializer, FlightSerializer
from booking.serializers import OrderSerializer
from core.services import SettingsService
from core.serializers import BusinessRulesSerializer


class NoticeSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=100)
    message = serializers.CharField()
    type = serializers.ChoiceField(choices=Notification.NOTIF_TYPE_CHOICES, default='system')


class AdminFlightViewSet(FlightWriteMixin, viewsets.ModelViewSet):
    """
    管理员航班管理API
    """
    permission_classes = [IsStaffUser | IsAdminUser]
    queryset = Flight.objects.all().order_by('-departure_time')
    serializer_class = FlightSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status']
    search_fields = ['flight_number', 'airline_name', 'departure_city', 'arrival_city']
    ordering_fields = ['id', 'flight_number', 'departure_city', 'arrival_city', 'departure_time',
                       'arrival_time', 'capacity', 'available_seats', 'status']
    ordering = ['-departure_time', '-id']
    pagination_class = ClientPageNumberPagination

    def get_queryset(self):
        queryset = super().get_queryset()
        # 支持日期过滤
        date = self.request.query_params.get('date')
        if date:
            queryset = queryset.filter(departure_time__date=serializers.DateField().run_validation(date))
        return queryset

    @action(detail=True, methods=['patch'])
    def status(self, request, pk=None):
        return self.set_status(request.data.get('status'))

    @action(detail=True, methods=['get'])
    def passengers(self, request, pk=None):
        flight = self.get_object()
        tickets = Ticket.objects.filter(
            flight=flight, order__status__in=['paid', 'completed'], status__in=['valid', 'used']
        ).select_related('order').order_by('passenger_name', 'pk')
        return Response({
            'flight': self.get_serializer(flight).data,
            'passengers': [{
                'id': ticket.pk,
                'order_id': ticket.order_id,
                'order_number': ticket.order.order_number,
                'ticket_number': ticket.ticket_number,
                'passenger_name': ticket.passenger_name,
                'passenger_id_number': mask_id_number(ticket.passenger_id_number),
                'cabin_class': ticket.cabin_class,
                'seat_number': ticket.seat_number,
                'checked_in': ticket.checked_in,
                'status': ticket.status,
            } for ticket in tickets],
        })

    @action(detail=True, methods=['get', 'put'])
    @transaction.atomic
    def pricing(self, request, pk=None):
        flight = self.get_object()
        if request.method == 'PUT':
            serializer = FareSerializer(flight, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        data = self.get_serializer(flight).data
        data.update({
            'discounted_price': data['cabin_fares']['economy'],
            'cabin_multipliers': CABIN_MULTIPLIERS,
            'airport_fee': AIRPORT_FEE,
            'fuel_fee': FUEL_FEE,
        })
        return Response(data)


class AdminUserViewSet(UserManagementViewSet):
    """管理员用户管理 API。"""

    permission_classes = [IsStaffUser | IsAdminUser]
    queryset = User.objects.all().order_by('-date_joined')
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['role', 'is_active']
    search_fields = ['username', 'email', 'phone']
    pagination_class = None  # 禁用分页，返回所有用户

    def get_queryset(self):
        queryset = super().get_queryset()
        # 支持状态过滤（前端使用 status 参数）
        status_param = self.request.query_params.get('status')
        if status_param == 'active':
            queryset = queryset.filter(is_active=True)
        elif status_param == 'inactive':
            queryset = queryset.filter(is_active=False)
        elif status_param == 'locked':
            queryset = queryset.filter(is_active=False)
        return queryset

    @action(detail=True, methods=['patch'])
    def status(self, request, pk=None):
        value = serializers.ChoiceField(choices=['active', 'inactive']).run_validation(
            request.data.get('status')
        )
        serializer = self.get_serializer(self.get_object(), data={'is_active': value == 'active'}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def reset_password(self, request, pk=None):
        serializer = self.get_serializer(
            self.get_object(), data={'password': request.data.get('password')}, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'status': 'password updated'})

    @action(detail=True, methods=['get'])
    def orders(self, request, pk=None):
        orders = self.get_object().orders.prefetch_related('tickets__flight').order_by('-created_at')
        return Response(OrderSerializer(orders, many=True).data)

    @action(detail=True, methods=['post'])
    def send_notification(self, request, pk=None):
        user = self.get_object()
        serializer = NoticeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        notice = create_notification(user, data['title'], data['message'], data['type'])
        return Response({'id': notice.pk, 'status': 'notification sent'}, status=status.HTTP_201_CREATED)


class AdminOrderViewSet(viewsets.ReadOnlyModelViewSet):
    """
    管理员订单管理API
    """
    permission_classes = [IsStaffUser | IsAdminUser]
    queryset = Order.objects.all().order_by('-created_at')
    serializer_class = OrderSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['status']
    search_fields = ['order_number', 'contact_name', 'contact_phone']
    pagination_class = None  # 禁用分页，返回所有订单

    def get_queryset(self):
        queryset = super().get_queryset().prefetch_related('tickets__flight')
        # 支持日期过滤
        date = self.request.query_params.get('date')
        if date:
            queryset = queryset.filter(created_at__date=serializers.DateField().run_validation(date))
        return queryset

    @action(detail=True, methods=['patch'])
    def status(self, request, pk=None):
        change_order_status(self.get_object(), request.data.get('status'))
        return Response({'status': 'order status updated'})

    @action(detail=True, methods=['post'])
    def refund(self, request, pk=None):
        order = self.get_object()
        amount = serializers.DecimalField(max_digits=10, decimal_places=2).run_validation(
            request.data.get('amount', order.total_price)
        )
        cancel_order(order, refund=True, amount=amount)
        return Response({'status': 'refund processed'})

    @action(detail=True, methods=['get'])
    def payment(self, request, pk=None):
        order = self.get_object()
        payment = getattr(order, 'payment', None)
        return Response({
            'id': payment.pk if payment else None,
            'order_number': order.order_number,
            'amount': payment.amount if payment else order.total_price,
            'status': payment.status if payment else None,
            'payment_method': payment.method if payment else order.payment_method,
            'payment_time': order.paid_at,
            'transaction_id': payment.transaction_id if payment else None,
        })


class SiteSettingsView(APIView):
    """
    站点设置 API
    
    - 1.1: 配置站点名称、Logo URL、Favicon
    - 1.2: 配置联系邮箱、电话、地址
    - 1.3: 配置版权文本、ICP备案号
    - 1.4: 设置更新后立即生效
    - 1.5: 验证 URL 格式
    """
    permission_classes = [IsStaffUser]
    
    def get(self, request):
        """
        GET /api/admin/settings/site/
        
        获取所有站点设置
        """
        settings_data = SettingsService.get_site_settings()
        return Response(settings_data)
    
    def put(self, request):
        """
        PUT /api/admin/settings/site/
        
        更新站点设置
        """
        result = SettingsService.update_site_settings(request.data, request.user)
        
        if result['success']:
            return Response({'message': '站点设置已更新'})
        
        return Response(result['errors'], status=status.HTTP_400_BAD_REQUEST)



class BusinessRulesView(APIView):
    """
    业务规则设置 API
    
    - 2.1: 配置订单支付超时时间（默认30分钟）
    - 2.2: 配置退款费率
    - 2.3: 配置改签费率
    - 2.4: 配置值机开放时间（起飞前小时数）
    - 2.5: 更新时记录变更历史（管理员用户和时间戳）
    """
    permission_classes = [IsStaffUser]
    
    def get(self, request):
        """
        GET /api/admin/settings/business/
        
        获取所有业务规则设置
        """
        rules_data = SettingsService.get_business_rules()
        return Response(rules_data)
    
    def put(self, request):
        """
        PUT /api/admin/settings/business/
        
        更新业务规则设置
        """
        serializer = BusinessRulesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        SettingsService.update_business_rules(serializer.validated_data, request.user)
        return Response({'message': '业务规则已更新'})



class SettingsHistoryView(APIView):
    """
    设置变更历史查询 API
    
    - 记录业务规则变更的管理员用户和时间戳
    - 支持按分类过滤历史记录
    """
    permission_classes = [IsStaffUser]
    
    def get(self, request):
        """
        GET /api/admin/settings/history/
        
        获取设置变更历史
        
        Query Parameters:
            category (optional): 过滤分类 ('site' 或 'business')
            limit (optional): 返回记录数量限制，默认50
        """
        category = request.query_params.get('category')
        limit = serializers.IntegerField(min_value=1, max_value=500).run_validation(request.query_params.get('limit', 50))
        
        history = SettingsService.get_settings_history(category, limit)
        
        # 序列化历史记录
        history_data = [{
            'id': h.id,
            'setting_key': h.setting.key,
            'setting_category': h.setting.category,
            'old_value': h.old_value,
            'new_value': h.new_value,
            'changed_by': h.changed_by.username if h.changed_by else None,
            'changed_at': h.changed_at.isoformat(),
        } for h in history]
        
        return Response(history_data)
