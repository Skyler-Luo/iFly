from collections import Counter
from decimal import Decimal
from math import ceil

from django.utils import timezone
from rest_framework import serializers
from .models import Flight
from .seating import SeatLayout
from .services import notify_subscribers
from .pricing import CABIN_MULTIPLIERS, cabin_fare


class FareSerializer(serializers.ModelSerializer):
    class Meta:
        model = Flight
        fields = ['price', 'discount']
        extra_kwargs = {
            'price': {'min_value': Decimal('0.01')},
            'discount': {'min_value': Decimal('0.01'), 'max_value': Decimal('1.00')},
        }

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError('请填写票价或折扣率')
        return attrs

    def update(self, instance, validated_data):
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save(update_fields=[*validated_data, 'updated_at'])
        return instance


class FlightSerializer(serializers.ModelSerializer):
    cabin_fares = serializers.SerializerMethodField()
    subscribed = serializers.BooleanField(read_only=True, default=False)

    def update(self, instance, validated_data):
        # 售罄和恢复余票不属于运行计划变更。
        fields = ('flight_number', 'departure_time', 'arrival_time', 'departure_city', 'arrival_city',
                  'actual_departure_time', 'actual_arrival_time', 'gate', 'boarding_time',
                  'departure_airport', 'arrival_airport', 'departure_airport_code', 'arrival_airport_code',
                  'departure_terminal', 'arrival_terminal', 'direct_flight')
        changed = any(key in validated_data and validated_data[key] != getattr(instance, key) for key in fields)
        status = validated_data.get('status', instance.status)
        if status != instance.status and {status, instance.status} != {'full', 'scheduled'}:
            changed = True
        gate_changed = 'gate' in validated_data and validated_data['gate'] != instance.gate
        flight = super().update(instance, validated_data)
        if gate_changed:
            flight.ticket_set.filter(checked_in=True, status__in=['valid', 'used']).update(
                gate=flight.gate or '待公布', updated_at=timezone.now()
            )
        if changed:
            notify_subscribers([flight.pk])
        return flight

    def validate_flight_number(self, value):
        return value.strip().upper()

    def get_cabin_fares(self, obj):
        return {cabin: cabin_fare(obj, cabin) for cabin in CABIN_MULTIPLIERS}

    class Meta:
        model = Flight
        fields = '__all__'
        extra_kwargs = {
            **FareSerializer.Meta.extra_kwargs,
            'capacity': {'min_value': 1},
            'baggage_allowance': {'min_value': 0},
            'available_seats': {'required': False, 'min_value': 0},
            'seat_rows': {'min_value': 0},
            'seats_per_row': {'min_value': 0, 'max_value': 26},
        }

    def validate(self, attrs):
        def value(field):
            return attrs.get(field, getattr(self.instance, field, None))

        if value('arrival_time') <= value('departure_time'):
            raise serializers.ValidationError({'arrival_time': '到达时间必须晚于起飞时间'})
        if value('arrival_city') == value('departure_city'):
            raise serializers.ValidationError({'arrival_city': '出发地和目的地不能相同'})

        for key in ('departure_airport_code', 'arrival_airport_code'):
            if attrs.get(key):
                code = attrs[key].upper()
                if not (len(code) == 3 and code.isascii() and code.isalpha()):
                    raise serializers.ValidationError({key: '机场三字码须为 3 个英文字母'})
                attrs[key] = code
        if value('boarding_time') and value('boarding_time') >= (value('actual_departure_time') or value('departure_time')):
            raise serializers.ValidationError({'boarding_time': '登机时间应早于起飞时间'})

        actual_departure = value('actual_departure_time')
        actual_arrival = value('actual_arrival_time')
        if actual_departure or actual_arrival:
            if value('status') == 'canceled':
                raise serializers.ValidationError({'status': '取消航班不能同时保留实际起降时间'})
            if not actual_departure or (actual_arrival and actual_arrival <= actual_departure):
                raise serializers.ValidationError({'actual_arrival_time': '请填写实际起飞时间，到达时间须晚于起飞时间'})
            if (actual_arrival or actual_departure) > timezone.now():
                raise serializers.ValidationError({'actual_departure_time': '实际起降时间不能晚于当前时间'})
            if 'status' in attrs and attrs['status'] != 'departed':
                raise serializers.ValidationError({'status': '如需恢复待起飞状态，请先清空实际起降时间'})
            attrs['status'] = 'departed'

        capacity = value('capacity')
        if self.instance:
            # 库存由出票、取消及改签维护，改机型时保留已占用（含待支付）的座位。
            occupied = self.instance.capacity - self.instance.available_seats
            available = capacity - occupied
            if available < 0:
                raise serializers.ValidationError({'capacity': f'座位数不能少于已占用的 {occupied} 个座位'})
            if 'available_seats' in attrs and attrs['available_seats'] != available:
                raise serializers.ValidationError({'available_seats': '剩余座位由系统计算，请勿直接修改'})
        else:
            available = attrs.get('available_seats', capacity)
        if available > capacity:
            raise serializers.ValidationError({'available_seats': '剩余座位不能超过总座位数'})
        layout_changed = not self.instance or any(
            key in attrs and attrs[key] != getattr(self.instance, key)
            for key in ('capacity', 'seat_rows', 'seats_per_row')
        )
        if layout_changed:
            width = value('seats_per_row') or 6
            rows = ceil(capacity / width)
            if 'seat_rows' in attrs and attrs['seat_rows'] not in (0, rows):
                raise serializers.ValidationError({'seat_rows': f'当前座位数与每排座位数需要 {rows} 排'})
            attrs['seat_rows'] = rows
            if self.instance:
                layout = SeatLayout(capacity, rows, width)
                sold = Counter()
                tickets = self.instance.ticket_set.filter(status__in=['valid', 'used'])
                for cabin, seat in tickets.values_list('cabin_class', 'seat_number'):
                    sold[cabin] += 1
                    if sold[cabin] > layout.capacity(cabin) or (seat and not layout.contains(seat.upper())):
                        raise serializers.ValidationError({'capacity': '调整后的布局无法容纳已出票或已占用的座位'})
        attrs['available_seats'] = available
        flight_status = value('status') or 'scheduled'
        if flight_status in ('scheduled', 'full'):
            if attrs.get('status') == 'full' and available and (
                not self.instance or self.instance.status != 'full'
            ):
                raise serializers.ValidationError({'status': '仍有空余座位，不能标记为已满'})
            attrs['status'] = 'scheduled' if available else 'full'
        return attrs
