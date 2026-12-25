from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from core.config.airport_data import airport_label
from core.services import SettingsService
from core.utils import mask_id_number
from flight.models import Flight
from flight.pricing import AIRPORT_FEE, FUEL_FEE, cabin_fare, refund_fee
from .models import Order, Ticket
from .services import TimeoutService, InventoryService


class OrderActionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, allow_blank=True, default='')


class CheckinLookupSerializer(serializers.Serializer):
    ticket_number = serializers.CharField(max_length=50)
    id_number = serializers.CharField(max_length=50)
    passenger_name = serializers.CharField(max_length=100, required=False)
    flight_number = serializers.CharField(max_length=20, required=False)
    phone = serializers.CharField(max_length=20)


class TicketSerializer(serializers.ModelSerializer):
    passenger_id_number = serializers.SerializerMethodField()
    flight_number = serializers.SerializerMethodField()
    departure_city = serializers.SerializerMethodField()
    arrival_city = serializers.SerializerMethodField()
    departure_time = serializers.SerializerMethodField()
    arrival_time = serializers.SerializerMethodField()
    # 添加更多航班相关字段
    airline_name = serializers.SerializerMethodField()
    airline_logo = serializers.SerializerMethodField()
    departure_airport = serializers.SerializerMethodField()
    arrival_airport = serializers.SerializerMethodField()
    duration = serializers.SerializerMethodField()
    flight_status = serializers.SerializerMethodField()
    # 添加前端需要的嵌套字段
    order_number = serializers.SerializerMethodField()
    order_id = serializers.SerializerMethodField()
    flight_info = serializers.SerializerMethodField()
    seat_info = serializers.SerializerMethodField()
    passenger_info = serializers.SerializerMethodField()
    # 前端状态映射
    frontend_status = serializers.SerializerMethodField()
    refund_fee = serializers.SerializerMethodField()
    checkin_open_time = serializers.SerializerMethodField()
    payment_mode = serializers.SerializerMethodField()

    def get_payment_mode(self, obj):
        return 'demo' if settings.DEMO_PAYMENTS_ENABLED else 'unavailable'

    def _rules(self):
        if 'business_rules' not in self.context:
            self.context['business_rules'] = SettingsService.get_business_rules()
        return self.context['business_rules']

    def get_refund_fee(self, obj):
        if obj.refunded_amount is not None:
            return obj.price - obj.refunded_amount
        return refund_fee(obj.price, self._rules()['refund_fee_rate'])

    def get_checkin_open_time(self, obj):
        return obj.flight.departure_time - timedelta(hours=self._rules()['checkin_hours_before'])

    class Meta:
        model = Ticket
        fields = '__all__'

    def get_passenger_id_number(self, obj):
        return mask_id_number(obj.passenger_id_number)

    def get_flight_number(self, obj):
        return obj.flight.flight_number if obj.flight else None

    def get_departure_city(self, obj):
        return obj.flight.departure_city if obj.flight else None

    def get_arrival_city(self, obj):
        return obj.flight.arrival_city if obj.flight else None

    def get_departure_time(self, obj):
        return obj.flight.departure_time if obj.flight else None

    def get_arrival_time(self, obj):
        return obj.flight.arrival_time if obj.flight else None

    # 添加获取新字段的方法
    def get_airline_name(self, obj):
        return obj.flight.airline_name if obj.flight else "未知航空"

    def get_airline_logo(self, obj):
        return None

    def get_departure_airport(self, obj):
        return airport_label(obj.flight, 'departure')

    def get_arrival_airport(self, obj):
        return airport_label(obj.flight, 'arrival')

    def get_duration(self, obj):
        flight = obj.flight
        if not flight.departure_time or not flight.arrival_time:
            return None
        return int((flight.arrival_time - flight.departure_time).total_seconds() // 60)

    def get_flight_status(self, obj):
        return obj.flight.status

    def get_order_number(self, obj):
        """获取订单编号"""
        return obj.order.order_number if obj.order else None

    def get_order_id(self, obj):
        """获取订单ID"""
        return obj.order.id if obj.order else None

    def get_flight_info(self, obj):
        """获取航班信息（前端嵌套格式）"""
        if not obj.flight:
            return None
        return {
            'airline': obj.flight.airline_name or '未知航空',
            'flight_number': obj.flight.flight_number,
            'departure_city': obj.flight.departure_city,
            'departure_airport': self.get_departure_airport(obj),
            'departure_time': obj.flight.departure_time.isoformat() if obj.flight.departure_time else None,
            'arrival_city': obj.flight.arrival_city,
            'arrival_airport': self.get_arrival_airport(obj),
            'arrival_time': obj.flight.arrival_time.isoformat() if obj.flight.arrival_time else None,
        }

    def get_seat_info(self, obj):
        """获取座位信息（前端嵌套格式）"""
        cabin_class_map = {
            'economy': '经济舱',
            'business': '商务舱',
            'first': '头等舱',
        }
        return {
            'cabin_class': cabin_class_map.get(obj.cabin_class, obj.cabin_class),
            'seat_number': obj.seat_number,
        }

    def get_passenger_info(self, obj):
        """获取乘客信息（前端嵌套格式）"""
        id_card = mask_id_number(obj.passenger_id_number)
        return {
            'name': obj.passenger_name,
            'id_card': id_card,
        }

    def get_frontend_status(self, obj):
        """获取前端状态"""

        if obj.status != 'valid':
            return obj.status.upper()
        if obj.order.status not in ('paid', 'completed'):
            return obj.order.status.upper()
        if obj.flight.status == 'canceled':
            return 'FLIGHT_CANCELED'
        if obj.flight.status == 'departed' or obj.flight.departure_time <= timezone.now():
            return 'EXPIRED'
        return 'UNUSED'


class OrderSerializer(serializers.ModelSerializer):
    tickets = TicketSerializer(many=True, read_only=True)
    # 添加前端期望的字段
    total_amount = serializers.SerializerMethodField(read_only=True)
    order_number = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    # 添加剩余支付时间字段
    remaining_time = serializers.SerializerMethodField(read_only=True)
    payment_mode = serializers.SerializerMethodField()

    def get_payment_mode(self, obj):
        return 'demo' if settings.DEMO_PAYMENTS_ENABLED else 'unavailable'
    # 添加乘客列表字段（从机票中提取）
    passengers = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Order
        fields = '__all__'
        read_only_fields = ('user', 'total_price', 'payment_method', 'paid_at', 'expires_at',
                            'price_details', 'cancel_reason')

    def update(self, instance, validated_data):
        # 修改联系人时只更新提交的字段，避免覆盖并发支付或取消的结果。
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if validated_data:
            instance.save(update_fields=list(validated_data))
        return instance

    def get_total_amount(self, obj):
        # 为了兼容前端，将total_price映射为total_amount
        return obj.total_price
    
    def get_remaining_time(self, obj):
        """
        获取订单剩余支付时间（秒）。
        
        仅对待支付状态的订单返回剩余时间，其他状态返回 0。
        """
        return TimeoutService.get_remaining_time(obj)
    
    def get_passengers(self, obj):
        """
        从订单关联的机票中提取乘客信息列表。
        
        返回去重后的乘客列表，包含姓名、证件类型、证件号码等信息。
        """
        passengers = []
        seen_ids = set()
        
        for ticket in obj.tickets.all():
            # 使用证件号码作为唯一标识去重
            if ticket.passenger_id_number not in seen_ids:
                seen_ids.add(ticket.passenger_id_number)
                id_number = mask_id_number(ticket.passenger_id_number)
                passengers.append({
                    'id': ticket.id,
                    'name': ticket.passenger_name,
                    'id_type': ticket.passenger_id_type,
                    'id_number': id_number,
                    'phone': None  # 机票模型中没有存储乘客电话
                })
        
        return passengers

class PassengerInfoSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    gender = serializers.CharField(max_length=10, required=False)
    id_type = serializers.CharField(max_length=20, default='身份证')
    id_number = serializers.CharField(max_length=30)
    birth_date = serializers.DateField(required=False, allow_null=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    seat_number = serializers.CharField(max_length=10, required=False)  # 前端可能会传递此字段
    
    def validate_id_type(self, value):
        """将前端的 id_type 值转换为后端存储格式"""
        id_type_mapping = {
            'idcard': '身份证',
            'passport': '护照',
            'military': '军官证',
            'other': '其他',
            '身份证': '身份证',
            '护照': '护照',
            '其他': '其他',
        }
        return id_type_mapping.get(value, '身份证')

class ContactInfoSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    phone = serializers.CharField(max_length=20)
    email = serializers.EmailField()

class OrderCreateSerializer(serializers.ModelSerializer):
    flight_id = serializers.IntegerField(min_value=1, max_value=2**63-1, write_only=True)
    cabin_class = serializers.ChoiceField(choices=['economy', 'business', 'first'], write_only=True)
    seat_numbers = serializers.ListField(
        child=serializers.CharField(max_length=10), 
        write_only=True, 
        required=False,  # 座位号现在是可选的，将在值机时分配
        default=list
    )
    passengers = serializers.ListField(child=PassengerInfoSerializer(), allow_empty=False, write_only=True)
    contact_info = ContactInfoSerializer(write_only=True)
    payment_method = serializers.CharField(max_length=20, required=False, allow_blank=True)
    total_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    # 添加一个输出字段，返回订单编号
    order_number = serializers.CharField(read_only=True)

    class Meta:
        model = Order
        fields = ['flight_id', 'cabin_class', 'seat_numbers', 'passengers', 'contact_info',
                 'payment_method', 'total_price', 'order_number']

    @transaction.atomic
    def create(self, validated_data):
        flight_id = validated_data.pop('flight_id')
        cabin_class = validated_data.pop('cabin_class')
        seat_numbers = validated_data.pop('seat_numbers', [])  # 座位号可选
        passengers_data = validated_data.pop('passengers')
        rules = SettingsService.get_business_rules()
        maximum = rules['max_passengers_per_order']
        if len(passengers_data) > maximum:
            raise serializers.ValidationError({'passengers': f'每笔订单最多预订 {maximum} 位乘客'})
        identities = [(p['id_type'], p['id_number'].strip().upper()) for p in passengers_data]
        if len(set(identities)) != len(identities):
            raise serializers.ValidationError({'passengers': '同一乘客不可重复购票'})
        contact_info = validated_data.pop('contact_info')
        payment_method = validated_data.pop('payment_method', None)
        # 将空字符串转换为 None
        if payment_method == '':
            payment_method = None

        user = self.context['request'].user

        # 检查航班存在
        try:
            flight = Flight.objects.select_for_update().get(id=flight_id)
        except Flight.DoesNotExist:
            raise serializers.ValidationError('航班不存在')

        # 检查航班是否已起飞或已取消
        if flight.status != 'scheduled':
            raise serializers.ValidationError('该航班当前不可预订')
        
        # 检查航班起飞时间是否已过
        if flight.departure_time <= timezone.now():
            raise serializers.ValidationError('该航班已过起飞时间，无法预订')

        # 如果提供了座位号，校验座位数量与乘客数量一致
        if seat_numbers and len(seat_numbers) != len(passengers_data):
            raise serializers.ValidationError('座位数量必须与乘客数量一致')

        if InventoryService.cabin_availability(flight)[cabin_class] < len(passengers_data):
            raise serializers.ValidationError('所选舱位余票不足，请调整人数或选择其他舱位')
        seat_numbers = [InventoryService.normalize_seat(flight, seat, cabin_class) for seat in seat_numbers]
        if len(set(seat_numbers)) != len(seat_numbers):
            raise serializers.ValidationError('座位号不能重复')
        base_price = cabin_fare(flight, cabin_class)
        total_price = (base_price + AIRPORT_FEE + FUEL_FEE) * len(passengers_data)
        if base_price < 0 or total_price >= 100_000_000:
            raise serializers.ValidationError('订单金额超出范围')

        # 如果提供了座位号，检查每个座位是否可用
        if seat_numbers:
            for seat_number in seat_numbers:
                if not InventoryService.check_seat_availability(flight, seat_number):
                    raise serializers.ValidationError(f'座位{seat_number}已被占用')

        # 使用 InventoryService 预留座位（原子性操作，防止并发超售）
        seat_count = len(passengers_data)
        if not InventoryService.reserve_seats(flight, seat_count):
            raise serializers.ValidationError('航班座位不足')

        # 计算支付截止时间（默认 30 分钟）
        expires_at = timezone.now() + timedelta(
            minutes=rules['payment_timeout_minutes']
        )

        # 创建订单
        order = Order.objects.create(
            user=user,
            total_price=total_price,
            price_details=[
                {'name': '票面金额', 'amount': str(base_price * seat_count)},
                {'name': '机建费', 'amount': str(AIRPORT_FEE * seat_count)},
                {'name': '燃油附加费', 'amount': str(FUEL_FEE * seat_count)},
            ],
            status='pending',
            payment_method=payment_method,
            contact_name=contact_info.get('name'),
            contact_phone=contact_info.get('phone'),
            contact_email=contact_info.get('email'),
            expires_at=expires_at
        )

        # 创建机票（座位号可选，将在值机时分配）
        for i, passenger_data in enumerate(passengers_data):
            # 如果提供了座位号则使用，否则留空（值机时分配）
            seat_number = seat_numbers[i] if seat_numbers and i < len(seat_numbers) else None

            Ticket.objects.create(
                order=order,
                flight=flight,
                passenger_name=passenger_data['name'],
                passenger_id_type=passenger_data['id_type'],
                passenger_id_number=passenger_data['id_number'],
                seat_number=seat_number,  # 可以为空
                cabin_class=cabin_class,
                price=base_price,
                status='valid'
            )

        return order


class RescheduleLogSerializer(serializers.ModelSerializer):
    """
    改签记录序列化器。
    
    用于序列化改签记录，包含原机票、新机票、原航班、新航班、差价和手续费等信息。
    """
    
    # 原机票信息
    original_ticket_number = serializers.SerializerMethodField()
    original_passenger_name = serializers.SerializerMethodField()
    
    # 新机票信息
    new_ticket_number = serializers.SerializerMethodField()
    new_seat_number = serializers.SerializerMethodField()
    
    # 原航班信息
    original_flight_number = serializers.SerializerMethodField()
    original_departure_city = serializers.SerializerMethodField()
    original_arrival_city = serializers.SerializerMethodField()
    original_departure_time = serializers.SerializerMethodField()
    
    # 新航班信息
    new_flight_number = serializers.SerializerMethodField()
    new_departure_city = serializers.SerializerMethodField()
    new_arrival_city = serializers.SerializerMethodField()
    new_departure_time = serializers.SerializerMethodField()
    
    class Meta:
        from .models import RescheduleLog
        model = RescheduleLog
        fields = [
            'id',
            'original_ticket', 'original_ticket_number', 'original_passenger_name',
            'new_ticket', 'new_ticket_number', 'new_seat_number',
            'original_flight', 'original_flight_number', 
            'original_departure_city', 'original_arrival_city', 'original_departure_time',
            'new_flight', 'new_flight_number',
            'new_departure_city', 'new_arrival_city', 'new_departure_time',
            'price_difference', 'reschedule_fee', 'created_at'
        ]
        read_only_fields = fields
    
    def get_original_ticket_number(self, obj):
        """获取原机票编号"""
        return obj.original_ticket.ticket_number if obj.original_ticket else None
    
    def get_original_passenger_name(self, obj):
        """获取原机票乘客姓名"""
        return obj.original_ticket.passenger_name if obj.original_ticket else None
    
    def get_new_ticket_number(self, obj):
        """获取新机票编号"""
        return obj.new_ticket.ticket_number if obj.new_ticket else None
    
    def get_new_seat_number(self, obj):
        """获取新机票座位号"""
        return obj.new_ticket.seat_number if obj.new_ticket else None
    
    def get_original_flight_number(self, obj):
        """获取原航班号"""
        return obj.original_flight.flight_number if obj.original_flight else None
    
    def get_original_departure_city(self, obj):
        """获取原航班出发城市"""
        return obj.original_flight.departure_city if obj.original_flight else None
    
    def get_original_arrival_city(self, obj):
        """获取原航班到达城市"""
        return obj.original_flight.arrival_city if obj.original_flight else None
    
    def get_original_departure_time(self, obj):
        """获取原航班起飞时间"""
        return obj.original_flight.departure_time if obj.original_flight else None
    
    def get_new_flight_number(self, obj):
        """获取新航班号"""
        return obj.new_flight.flight_number if obj.new_flight else None
    
    def get_new_departure_city(self, obj):
        """获取新航班出发城市"""
        return obj.new_flight.departure_city if obj.new_flight else None
    
    def get_new_arrival_city(self, obj):
        """获取新航班到达城市"""
        return obj.new_flight.arrival_city if obj.new_flight else None
    
    def get_new_departure_time(self, obj):
        """获取新航班起飞时间"""
        return obj.new_flight.departure_time if obj.new_flight else None
