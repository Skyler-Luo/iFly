"""
订单与机票模块过滤器定义。
"""
import django_filters
from django.db.models import Q
from django.utils import timezone
from .models import Order, Ticket


class OrderFilter(django_filters.FilterSet):
    """订单过滤器"""
    
    status = django_filters.CharFilter(method='filter_status')
    start_date = django_filters.DateFilter(field_name='created_at', lookup_expr='date__gte')
    end_date = django_filters.DateFilter(field_name='created_at', lookup_expr='date__lte')
    order_number = django_filters.CharFilter(lookup_expr='icontains')
    created_at_after = django_filters.DateTimeFilter(
        field_name='created_at', lookup_expr='gte'
    )
    created_at_before = django_filters.DateTimeFilter(
        field_name='created_at', lookup_expr='lte'
    )
    min_price = django_filters.NumberFilter(
        field_name='total_price', lookup_expr='gte'
    )
    max_price = django_filters.NumberFilter(
        field_name='total_price', lookup_expr='lte'
    )
    
    class Meta:
        model = Order
        fields = ['status', 'order_number']
    
    def filter_status(self, queryset, name, value):
        """
        状态过滤，支持前端大写状态映射到后端小写状态
        """
        if not value:
            return queryset
        
        # 前端状态到后端状态的映射
        status_map = {
            'PENDING': 'pending',
            'PAID': 'paid',
            'COMPLETED': 'completed',
            'CANCELLED': 'canceled',
            'CANCELED': 'canceled',
        }
        
        backend_status = status_map.get(value.upper(), value.lower())
        return queryset.filter(status=backend_status)


class TicketFilter(django_filters.FilterSet):
    """机票过滤器"""
    
    status = django_filters.CharFilter(method='filter_status')
    flight = django_filters.NumberFilter(field_name='flight_id')
    passenger_name = django_filters.CharFilter(lookup_expr='icontains')
    
    class Meta:
        model = Ticket
        fields = ['status', 'flight', 'passenger_name']
    
    def filter_status(self, queryset, name, value):
        """状态过滤"""
        if not value:
            return queryset
        
        token = value.upper()
        if token == 'PENDING':
            return queryset.filter(status='valid', order__status='pending')
        if token in ('UNUSED', 'EXPIRED', 'FLIGHT_CANCELED'):
            paid = queryset.filter(status='valid', order__status__in=['paid', 'completed'])
            if token == 'FLIGHT_CANCELED':
                return paid.filter(flight__status='canceled')
            paid = paid.exclude(flight__status='canceled')
            departed = Q(flight__status='departed') | Q(flight__departure_time__lte=timezone.now())
            return paid.filter(departed) if token == 'EXPIRED' else paid.exclude(departed)
        return queryset.filter(status=value.lower())
