"""
Core 模块服务层。

包含系统设置服务，提供站点信息和业务规则的管理功能。
"""
import re
from typing import Optional
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email, URLValidator
from django.db import transaction
from .models import SystemSettings, SettingsHistory


class SettingsService:
    """
    系统设置服务类
    
    提供站点设置和业务规则的读取、更新功能。
    """
    
    SITE_FIELDS = ('site_name', 'logo_url', 'favicon_url', 'contact_email', 'contact_phone',
                   'contact_address', 'copyright_text', 'icp_number')

    @staticmethod
    def get_site_settings() -> dict:
        values = SystemSettings.get_category_settings('site')
        return {key: values.get(key, 'iFly' if key == 'site_name' else '') for key in SettingsService.SITE_FIELDS}

    @staticmethod
    def public_settings() -> dict:
        # 仅公开页面需要的字段，过滤旧初始化命令写入的示例联系方式。
        data = SettingsService.get_site_settings()
        examples = {
            'contact_phone': '400-888-8888', 'contact_email': 'support@ifly.example.com',
            'contact_address': '北京市朝阳区xxx大厦', 'icp_number': '京ICP备xxxxxxxx号',
            'copyright_text': '© 2024 iFly. All rights reserved.',
            'logo_url': '/static/images/logo.png'
        }
        for key, value in examples.items():
            if data[key] == value:
                data[key] = ''
        for key in ('logo_url', 'favicon_url'):
            if not SettingsService.validate_url(data[key]):
                data[key] = ''
        data['demo_data'] = getattr(settings, 'DEMO_DATA', False)
        data['max_passengers_per_order'] = SettingsService.get_business_rules()['max_passengers_per_order']
        return data

    @staticmethod
    def get_business_rules() -> dict:
        """
        获取业务规则设置
        
        - 2.1: 订单支付超时时间（默认30分钟）
        - 2.2: 退款费率
        - 2.3: 改签费率
        - 2.4: 值机开放时间（起飞前小时数）
        
        Returns:
            dict: 包含所有业务规则的字典
        """
        values = dict(SystemSettings.objects.filter(category='business').values_list('key', 'value'))
        return {
            'payment_timeout_minutes': int(values.get('payment_timeout', '30')),
            'max_passengers_per_order': min(9, max(1, int(values.get('max_passengers_per_order', '9')))),
            'refund_fee_rate': float(values.get('refund_fee_rate', '0.05')),
            'reschedule_fee_rate': float(values.get('reschedule_fee_rate', '0.05')),
            'checkin_hours_before': int(values.get('checkin_hours', '24')),
        }

    @staticmethod
    @transaction.atomic
    def update_site_settings(data: dict, user=None) -> dict:
        """
        更新站点设置
        
        - 1.4: 设置更新后立即生效，无需重启
        - 1.5: 验证 Logo 和 Favicon 的 URL 格式
        
        Args:
            data: 要更新的设置数据字典
            user: 执行更新的用户对象
            
        Returns:
            dict: 包含 success 状态和可能的 errors 信息
        """
        if not isinstance(data, dict):
            return {'success': False, 'errors': {'detail': '请提交站点配置对象'}}
        errors = {}
        for key, value in data.items():
            if key not in SettingsService.SITE_FIELDS or not isinstance(value, str):
                errors[key] = '无效的站点配置'
        if errors:
            return {'success': False, 'errors': errors}
        data = {k: v.strip() for k, v in data.items()}
        if 'site_name' in data and not data['site_name']:
            errors['site_name'] = '请输入站点名称'
        if data.get('contact_email'):
            try:
                validate_email(data['contact_email'])
            except ValidationError:
                errors['contact_email'] = '邮箱格式不正确'
        
        url_fields = ['logo_url', 'favicon_url']
        for url_field in url_fields:
            if url_field in data and data[url_field]:
                if not SettingsService.validate_url(data[url_field]):
                    errors[url_field] = '请输入有效的 HTTP、HTTPS 或站内路径'
        
        if errors:
            return {'success': False, 'errors': errors}
        
        for key, value in data.items():
            SystemSettings.set_value('site', key, str(value), user)
        
        return {'success': True}
    
    @staticmethod
    @transaction.atomic
    def update_business_rules(data: dict, user=None) -> dict:
        """
        更新业务规则设置
        
        - 更新时自动记录变更历史（通过 SystemSettings.set_value 实现）
        
        Args:
            data: 要更新的业务规则数据字典
            user: 执行更新的用户对象
            
        Returns:
            dict: 包含 success 状态
        """
        # 字段映射：前端字段名 -> 数据库键名
        field_mapping = {
            'payment_timeout_minutes': 'payment_timeout',
            'max_passengers_per_order': 'max_passengers_per_order',
            'refund_fee_rate': 'refund_fee_rate',
            'reschedule_fee_rate': 'reschedule_fee_rate',
            'checkin_hours_before': 'checkin_hours',
        }
        
        for field, db_key in field_mapping.items():
            if field in data:
                SystemSettings.set_value('business', db_key, str(data[field]), user)
        
        return {'success': True}
    
    @staticmethod
    def validate_url(url: str) -> bool:
        """
        验证 URL 格式
        
        - 支持 http://, https:// 协议
        - 支持相对路径 (以 / 开头)
        - 空字符串视为有效（允许清空 URL）
        
        Args:
            url: 要验证的 URL 字符串
            
        Returns:
            bool: URL 格式是否有效
        """
        if not url:
            return True
        
        if not isinstance(url, str) or re.search(r'[\s\\]', url):
            return False
        if url.startswith('/'):
            return not url.startswith('//')
        try:
            URLValidator(schemes=['http', 'https'])(url)
            return urlsplit(url).username is None
        except (ValidationError, ValueError):
            return False

    @staticmethod
    def get_settings_history(
        category: Optional[str] = None, 
        limit: int = 50
    ) -> list:
        """
        获取设置变更历史
        
        - 记录变更的管理员用户和时间戳
        
        Args:
            category: 可选的分类过滤（'site' 或 'business'）
            limit: 返回记录数量限制
            
        Returns:
            list: 变更历史记录列表
        """
        queryset = SettingsHistory.objects.select_related('setting', 'changed_by')
        
        if category:
            queryset = queryset.filter(setting__category=category)
        
        return list(queryset[:limit])
