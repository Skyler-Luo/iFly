"""航班视图模块，提供航班查询、预订、管理等 API 接口。"""
import logging
from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import serializers

from rest_framework import viewsets, permissions, filters as drf_filters, status
from rest_framework.decorators import action
from rest_framework.response import Response

from booking.models import Ticket
from booking.services import InventoryService
from core.config.airport_data import get_airport_info
from .filters import FlightFilter
from .models import Flight, FlightSubscription
from .seating import SeatLayout
from .pricing import AIRPORT_FEE, FUEL_FEE, CABIN_MULTIPLIERS, cabin_fare
from .serializers import FlightSerializer
from .schedule import export_schedule, import_schedule

class FlightWriteMixin:
    """管理接口和航班接口共用写入锁，避免将读到的旧库存写回数据库。"""

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method in ('PUT', 'PATCH', 'DELETE') or self.action in ('depart', 'cancel_flight', 'subscription'):
            return queryset.select_for_update()
        return queryset

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        flight = self.get_object()
        if Ticket.objects.filter(flight=flight).exists():
            raise serializers.ValidationError({'detail': '该航班已有出票记录，请改为取消航班'})
        self.perform_destroy(flight)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['get'])
    def export_csv(self, request):
        return export_schedule(self.filter_queryset(self.get_queryset()))

    @action(detail=False, methods=['post'])
    def import_csv(self, request):
        preview = serializers.BooleanField().run_validation(request.data.get('preview', False))
        return Response(import_schedule(request.FILES.get('file'), preview, self.get_serializer_context()))

    @transaction.atomic
    def set_status(self, flight_status):
        flight = self.get_object()
        serializer = self.get_serializer(flight, data={'status': flight_status}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class FlightViewSet(FlightWriteMixin, viewsets.ModelViewSet):
    queryset = Flight.objects.all()
    serializer_class = FlightSerializer
    filter_backends = [DjangoFilterBackend, drf_filters.OrderingFilter, drf_filters.SearchFilter]
    filterset_class = FlightFilter
    search_fields = ['flight_number', 'departure_city', 'arrival_city', 'aircraft_type']
    ordering_fields = ['departure_time', 'arrival_time', 'price']
    ordering = ['departure_time']

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == 'list' and self.request.user.is_authenticated:
            queryset = queryset.annotate(subscribed=Exists(FlightSubscription.objects.filter(
                flight_id=OuterRef('pk'), user=self.request.user
            )))
        return queryset

    def get_permissions(self):
        admin_actions = [
            'create', 'update', 'partial_update', 'destroy',
            'import_csv', 'export_csv', 'depart', 'cancel_flight'
        ]
        if self.action in admin_actions:
            permission_classes = [permissions.IsAdminUser]
        elif self.action in ['book', 'cancel_seat', 'subscription']:
            permission_classes = [permissions.IsAuthenticated]
        else:
            permission_classes = [permissions.AllowAny]
        return [permission() for permission in permission_classes]

    @action(detail=True, methods=['post', 'delete'])
    @transaction.atomic
    def subscription(self, request, pk=None):
        flight = self.get_object()
        if request.method == 'DELETE':
            flight.subscriptions.filter(user=request.user).delete()
            return Response({'subscribed': False})
        if flight.status in ('departed', 'canceled'):
            raise serializers.ValidationError({'detail': '已起飞或已取消的航班不能新增订阅'})
        flight.subscriptions.get_or_create(user=request.user)
        return Response({'subscribed': True})

    @action(detail=False, methods=['get'])
    def search(self, request):
        """搜索航班接口，支持多种过滤条件"""
        from django.utils import timezone
        
        queryset = self.get_queryset()
        
        # 获取查询参数
        departure_city = request.query_params.get('departure_city')
        arrival_city = request.query_params.get('arrival_city')
        departure_date = request.query_params.get('departure_date')
        min_price = request.query_params.get('min_price')
        max_price = request.query_params.get('max_price')
        available_seats = request.query_params.get('available_seats')
        
        # 使用logging替代print
        logger = logging.getLogger(__name__)
        logger.info(f"搜索航班: 出发城市={departure_city}, 到达城市={arrival_city}, 日期={departure_date}")
        
        # 默认只显示未起飞的航班（起飞时间大于当前时间）
        queryset = queryset.filter(departure_time__gt=timezone.now())
        
        # 排除已取消和已起飞的航班
        queryset = queryset.exclude(status__in=['canceled', 'departed'])
        
        # 应用过滤
        if departure_city:
            queryset = queryset.filter(departure_city__icontains=departure_city)
        if arrival_city:
            queryset = queryset.filter(arrival_city__icontains=arrival_city)
        if departure_date:
            # 假设格式为YYYY-MM-DD，查询当天所有航班
            queryset = queryset.filter(departure_time__date=serializers.DateField().run_validation(departure_date))
        if min_price:
            min_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal(0)).run_validation(min_price)
            queryset = queryset.filter(price__gte=min_price)
        if max_price:
            max_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal(0)).run_validation(max_price)
            queryset = queryset.filter(price__lte=max_price)
        if available_seats:
            available_seats = serializers.IntegerField(min_value=0, max_value=2147483647).run_validation(available_seats)
            queryset = queryset.filter(available_seats__gte=available_seats)
            
        # 默认按起飞时间排序
        queryset = queryset.order_by('departure_time')
        
        # 记录查询结果数量
        logger.info(f"查询结果: {queryset.count()}条航班记录")
        
        cabin = self._cabin_class(request) if request.query_params.get('cabin_class') else None
        flights, inventories = [], []
        for flight in InventoryService.with_cabin_sales(queryset):
            remaining = InventoryService.cabin_availability(flight)
            if cabin and remaining[cabin] < (available_seats or 1):
                continue
            flights.append(flight)
            inventories.append(remaining)
        results = self.get_serializer(flights, many=True).data
        for data, remaining in zip(results, inventories):
            data['cabin_seats'] = remaining
        return Response(results)

    @action(detail=True, methods=['post'])
    def book(self, request, pk=None):
        flight = self.get_object()
        if not InventoryService.reserve_seats(flight):
            return Response({'detail': '航班不可预订或无剩余座位'}, status=status.HTTP_400_BAD_REQUEST)
        flight.refresh_from_db()
        return Response(self.get_serializer(flight).data)

    @action(detail=True, methods=['post'])
    def cancel_seat(self, request, pk=None):
        flight = self.get_object()
        InventoryService.release_seats(flight)
        flight.refresh_from_db()
        return Response(self.get_serializer(flight).data)

    @action(detail=True, methods=['post'])
    def depart(self, request, pk=None):
        return self.set_status('departed')

    @action(detail=True, methods=['post'])
    def cancel_flight(self, request, pk=None):
        return self.set_status('canceled')

    @action(detail=True, methods=['get'])
    def seats(self, request, pk=None):
        """按所选舱位返回实际座位，最后一排可能不满。"""
        flight = self.get_object()
        cabin = self._cabin_class(request)
        layout = SeatLayout.for_flight(flight)
        start, end = layout.zones[cabin]
        occupied = {
            seat.upper() for seat in flight.ticket_set.filter(status__in=['valid', 'used'])
            .values_list('seat_number', flat=True) if seat
        }
        seat_map = []
        for row in range(start, end + 1):
            seats = [f"{row}{chr(ord('A') + col)}" for col in range(layout.seats_in_row(row))]
            seat_map.append([{'seat': seat, 'taken': seat in occupied} for seat in seats])
        return Response({
            'flight_id': flight.id, 'seat_map': seat_map,
            'occupied_seats': [item['seat'] for row in seat_map for item in row if item['taken']],
            'cabin_class': cabin, 'rows': len(seat_map), 'columns': layout.columns,
            'start_row': start, 'end_row': end,
        })

    @action(detail=True, methods=['get'])
    def fare(self, request, pk=None):
        """返回航班票价信息，包括各种舱位和折扣"""
        flight = self.get_object()
        base_price = flight.price
        
        passengers = serializers.IntegerField(min_value=1, max_value=2147483647).run_validation(
            request.query_params.get('passengers', 1)
        )
        cabin_class = self._cabin_class(request)
        fare_per_person = cabin_fare(flight, cabin_class)
        total_fare = fare_per_person * passengers

        return Response({
            'base_price': base_price,
            'cabin_class': cabin_class,
            'cabin_multiplier': CABIN_MULTIPLIERS[cabin_class],
            'discount': flight.discount,
            'fare_per_person': fare_per_person,
            'passengers': passengers,
            'total_fare': total_fare,
            'currency': 'CNY'  # 假设使用人民币
        })

    @staticmethod
    def _cabin_class(request):
        cabin = request.query_params.get('cabin_class', 'economy')
        if cabin == 'first_class':
            return 'first'
        return serializers.ChoiceField(choices=CABIN_MULTIPLIERS).run_validation(cabin)

    @action(detail=True, methods=['get'])
    def booking_info(self, request, pk=None):
        """返回航班预订详细信息，包括机场、时间、飞行距离等详细信息"""
        flight = self.get_object()
        
        # 获取参数
        cabin_class = self._cabin_class(request)
        
        # 计算飞行时长（分钟）
        duration_minutes = int((flight.arrival_time - flight.departure_time).total_seconds() / 60)
        
        cabin_price = cabin_fare(flight, cabin_class)
        remaining = InventoryService.cabin_availability(flight)[cabin_class]

        airport_info = {side: get_airport_info(flight, side) for side in ('departure', 'arrival')}

        # 返回详细信息，确保与前端期望的格式一致
        return Response({
            # 基本信息 - 确保ID字段存在
            'id': flight.id,
            'flightNumber': flight.flight_number,
            'flight_number': flight.flight_number,  # 兼容两种命名格式
            
            # 航空公司信息
            'airlineName': flight.airline_name,
            'airline_name': flight.airline_name,
            'airlineLogo': None,
            'airline_logo': None,
            
            # 城市信息
            'departureCity': flight.departure_city,
            'departure_city': flight.departure_city,
            'arrivalCity': flight.arrival_city,
            'arrival_city': flight.arrival_city,
            
            # 时间信息
            'departureTime': flight.departure_time,
            'departure_time': flight.departure_time,
            'arrivalTime': flight.arrival_time,
            'arrival_time': flight.arrival_time,
            'duration': duration_minutes,
            
            # 价格信息
            'price': float(flight.price),
            'payment_mode': 'demo' if settings.DEMO_PAYMENTS_ENABLED else 'unavailable',
            'gate': flight.gate,
            'boarding_time': flight.boarding_time,
            'cabinPrice': cabin_price,
            'cabin_price': cabin_price,
            'airport_fee': AIRPORT_FEE,
            'fuel_fee': FUEL_FEE,
            'discount': float(flight.discount),
            
            # 座位信息
            'availableSeats': remaining,
            'available_seats': remaining,
            
            # 航班信息
            'aircraft': flight.aircraft_type,
            'direct_flight': flight.direct_flight,
            'status': flight.status,
            
            # 机场详细信息
            'airports': airport_info,
            
            # 额外信息
            'baggageAllowance': flight.baggage_allowance,
            'baggage_allowance': flight.baggage_allowance,
            'mealService': flight.meal_service,
            'meal_service': flight.meal_service,
            'wifi': flight.wifi,
            'entertainment': flight.entertainment,
            'powerOutlets': flight.power_outlet,
            'power_outlets': flight.power_outlet,
            # 当前查询的舱位类型
            'cabinClass': cabin_class,
            'cabin_class': cabin_class
        })
