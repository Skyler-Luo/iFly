"""
accounts 序列化器模块。

提供用户和乘客相关的序列化器，用于 API 数据的序列化和反序列化。
"""
import re

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from .authentication import revoke_all
from rest_framework.exceptions import PermissionDenied

from .models import Passenger, User
from .permissions import is_app_admin


class PassengerSerializer(serializers.ModelSerializer):
    """乘客信息序列化器。"""

    class Meta:
        model = Passenger
        fields = [
            'id', 'name', 'id_card', 'passport_number', 'gender', 'birth_date'
        ]
        read_only_fields = ['id']


class UserSerializer(serializers.ModelSerializer):
    """用户信息序列化器。"""

    avatar_url = serializers.SerializerMethodField()
    is_admin = serializers.SerializerMethodField()
    can_manage_settings = serializers.BooleanField(source='is_staff', read_only=True)

    def get_is_admin(self, obj):
        return is_app_admin(obj)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'phone', 'role', 'is_active', 'is_admin',
            'date_joined', 'last_login', 'avatar', 'avatar_url', 'can_manage_settings',
            'real_name', 'id_card', 'gender', 'address'
        ]
        read_only_fields = ['id', 'date_joined', 'last_login']

    def get_avatar_url(self, obj):
        """获取用户头像的完整 URL。"""
        if obj.avatar and hasattr(obj.avatar, 'url'):
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.avatar.url)
            return obj.avatar.url
        return None


class ProfileSerializer(UserSerializer):
    class Meta(UserSerializer.Meta):
        read_only_fields = [*UserSerializer.Meta.read_only_fields, 'role', 'is_active']


class AdminUserSerializer(UserSerializer):
    """管理端创建和修改账号，不返回密码或接受 Django 权限字段。"""

    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    can_edit = serializers.SerializerMethodField()
    can_assign_role = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = [
            'id', 'username', 'email', 'phone', 'role', 'is_active', 'is_admin', 'date_joined',
            'avatar_url', 'real_name', 'address', 'password', 'can_edit', 'can_assign_role',
        ]

    def get_can_edit(self, obj):
        actor = self.context['request'].user
        return actor.pk != obj.pk and not obj.is_superuser and (
            actor.is_superuser or not (obj.is_staff or is_app_admin(obj))
        )

    def get_can_assign_role(self, obj):
        return self.context['request'].user.is_superuser

    def validate(self, attrs):
        if self.instance and not self.get_can_edit(self.instance):
            raise PermissionDenied('不能在这里修改本人或受保护的管理账号')
        if attrs.get('role') == 'admin' and not self.get_can_assign_role(self.instance):
            raise PermissionDenied('只有超级用户可授予管理员角色')
        if not self.instance and 'password' not in attrs:
            raise serializers.ValidationError({'password': '请设置初始密码'})
        if 'password' in attrs:
            user = User(**{key: attrs.get(key, getattr(self.instance, key, ''))
                           for key in ('username', 'email')})
            try:
                validate_password(attrs['password'], user)
            except DjangoValidationError as error:
                raise serializers.ValidationError({'password': error.messages})
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)

    @transaction.atomic
    def update(self, instance, validated_data):
        instance = User.objects.select_for_update().get(pk=instance.pk)
        password = validated_data.pop('password', None)
        if password:
            instance.set_password(password)
            validated_data['password'] = instance.password
        if password or validated_data.get('is_active') is False or (
            'role' in validated_data and validated_data['role'] != instance.role
        ):
            revoke_all(instance)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if validated_data:
            instance.save(update_fields=list(validated_data))
        return instance


class UserRegistrationSerializer(serializers.ModelSerializer):
    """用户注册序列化器。"""

    password = serializers.CharField(
        write_only=True, required=True, validators=[validate_password]
    )
    password2 = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ['username', 'password', 'password2', 'email', 'phone']

    def validate(self, attrs):
        """验证两次输入的密码是否一致。"""
        if attrs['password'] != attrs.pop('password2'):
            raise serializers.ValidationError(
                {"password": "两次输入的密码不匹配"}
            )
        return attrs

    def create(self, validated_data):
        """创建新用户。"""
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            phone=validated_data.get('phone', ''),
        )
        user.set_password(validated_data['password'])
        user.save()
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    """用户信息更新序列化器。"""

    class Meta:
        model = User
        fields = [
            'email', 'phone', 'avatar', 'real_name', 'id_card', 'gender',
            'address'
        ]

    def validate_id_card(self, value):
        """验证身份证号码格式。"""
        if value:
            pattern = r'(^\d{15}$)|(^\d{18}$)|(^\d{17}(\d|X|x)$)'
            if not re.match(pattern, value):
                raise serializers.ValidationError("无效的身份证号码格式")
        return value

    def validate_phone(self, value):
        """验证手机号码格式。"""
        if value:
            pattern = r'^1[3456789]\d{9}$'
            if not re.match(pattern, value):
                raise serializers.ValidationError("无效的手机号码格式")
        return value


class PasswordChangeSerializer(serializers.Serializer):
    """
    密码修改序列化器。

    用于验证密码修改请求，不涉及模型的创建或更新操作。
    """

    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(
        required=True, validators=[validate_password]
    )
    new_password2 = serializers.CharField(required=True)

    def validate(self, attrs):
        """验证两次输入的新密码是否一致。"""
        if attrs['new_password'] != attrs['new_password2']:
            raise serializers.ValidationError(
                {"new_password": "两次输入的新密码不匹配"}
            )
        return attrs

    def create(self, validated_data):
        """
        不支持创建操作。

        密码修改通过视图层直接处理，此方法仅为满足 Serializer 接口要求。
        """
        raise NotImplementedError("PasswordChangeSerializer 不支持 create 操作")

    def update(self, instance, validated_data):
        """
        不支持更新操作。

        密码修改通过视图层直接处理，此方法仅为满足 Serializer 接口要求。
        """
        raise NotImplementedError("PasswordChangeSerializer 不支持 update 操作")
