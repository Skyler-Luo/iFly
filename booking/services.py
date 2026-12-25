"""
订单与机票模块服务层。

本模块包含订单增强功能的核心业务逻辑服务，包括座位库存管理、订单超时处理和改签服务。
"""
from collections import Counter
from math import ceil
from datetime import timedelta
from decimal import Decimal
from typing import Dict, Any

from django.conf import settings
from django.db import transaction
from django.db.models import F, Prefetch, QuerySet
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from core.services import SettingsService
from flight.models import Flight
from flight.pricing import cabin_fare
from flight.seating import SeatLayout
from booking.models import Order, Ticket, RescheduleLog


class InventoryService:
    """
    座位库存服务类。
    
    确保座位库存的一致性，防止并发超售问题。
    使用数据库事务和行级锁定来保证原子性操作。
    """
    
    @staticmethod
    @transaction.atomic
    def reserve_seats(flight: Flight, count: int = 1) -> bool:
        """
        预留座位（使用 select_for_update 锁定防止并发超售）。
        
        Args:
            flight: 航班对象
            count: 预留座位数，默认为 1
            
        Returns:
            是否预留成功
            
        Raises:
            ValueError: 当 count 小于等于 0 时
        """
        if count <= 0:
            raise ValueError("预留座位数必须大于 0")
        
        # 使用 select_for_update 锁定航班记录，防止并发修改
        locked_flight = Flight.objects.select_for_update().get(pk=flight.pk)
        
        # 检查是否有足够的可用座位
        if (locked_flight.available_seats < count or locked_flight.status != 'scheduled'
                or locked_flight.departure_time <= timezone.now()):
            return False
        
        # 扣减可用座位数
        locked_flight.available_seats = F('available_seats') - count
        locked_flight.save(update_fields=['available_seats', 'updated_at'])
        
        # 刷新对象以获取更新后的值
        locked_flight.refresh_from_db()
        
        # 更新航班状态
        InventoryService._update_flight_status(locked_flight)
        
        return True
    
    @staticmethod
    @transaction.atomic
    def release_seats(flight: Flight, count: int = 1) -> bool:
        """
        释放座位。
        
        Args:
            flight: 航班对象
            count: 释放座位数，默认为 1
            
        Returns:
            是否释放成功
            
        Raises:
            ValueError: 当 count 小于等于 0 时
        """
        if count <= 0:
            raise ValueError("释放座位数必须大于 0")
        
        # 使用 select_for_update 锁定航班记录
        locked_flight = Flight.objects.select_for_update().get(pk=flight.pk)
        
        # 计算释放后的座位数，确保不超过总容量
        new_available = min(locked_flight.available_seats + count, locked_flight.capacity)
        
        # 更新可用座位数
        locked_flight.available_seats = new_available
        locked_flight.save(update_fields=['available_seats', 'updated_at'])
        
        # 更新航班状态
        InventoryService._update_flight_status(locked_flight)
        
        return True
    
    @staticmethod
    def normalize_seat(flight, seat, cabin=None):
        value = seat.strip().upper() if isinstance(seat, str) else ''
        layout = SeatLayout.for_flight(flight)
        if not layout.contains(value, cabin if flight.seat_rows else None):
            raise ValidationError({'detail': '请选择所购舱位座位图中的有效座位', 'code': 'INVALID_SEAT'})
        return value

    @staticmethod
    def with_cabin_sales(queryset):
        return queryset.prefetch_related(Prefetch(
            'ticket_set', to_attr='cabin_sales',
            queryset=Ticket.objects.filter(status__in=['valid', 'used']).only('flight_id', 'cabin_class'),
        ))

    @staticmethod
    def cabin_availability(flight):
        layout = SeatLayout.for_flight(flight)
        if hasattr(flight, 'cabin_sales'):
            sold = Counter(t.cabin_class for t in flight.cabin_sales)
        else:
            sold = Counter(flight.ticket_set.filter(status__in=['valid', 'used'])
                           .values_list('cabin_class', flat=True))
        return {
            cabin: max(0, min(flight.available_seats, layout.capacity(cabin) - sold[cabin]))
            for cabin in layout.zones
        }

    @staticmethod
    def check_seat_availability(flight: Flight, seat_number: str) -> bool:
        """
        检查特定座位是否可用。
        
        Args:
            flight: 航班对象
            seat_number: 座位号
            
        Returns:
            座位是否可用
        """
        # 检查航班是否有可用座位
        if flight.available_seats <= 0:
            return False
        
        # 检查该座位是否已被有效机票占用
        is_occupied = Ticket.objects.filter(
            flight=flight,
            seat_number__iexact=seat_number,
            status__in=['valid', 'used']
        ).exists()
        
        return not is_occupied
    
    @staticmethod
    def _update_flight_status(flight: Flight) -> None:
        """
        根据可用座位数更新航班状态。
        
        当可用座位数为 0 时，状态更新为 'full'；
        当可用座位数大于 0 且当前状态为 'full' 时，状态恢复为 'scheduled'。
        
        Args:
            flight: 航班对象
        """
        if flight.available_seats <= 0 and flight.status != 'full':
            flight.status = 'full'
            flight.save(update_fields=['status', 'updated_at'])
        elif flight.available_seats > 0 and flight.status == 'full':
            flight.status = 'scheduled'
            flight.save(update_fields=['status', 'updated_at'])


class TimeoutService:
    """
    订单超时服务类。
    
    处理订单超时取消逻辑，包括获取超时订单、取消超时订单、
    处理所有超时订单以及计算剩余支付时间。
    """
    
    
    @staticmethod
    def get_expired_orders():
        """
        获取已超时的待支付订单。
        
        Returns:
            超时订单的 QuerySet
        """
        now = timezone.now()
        return Order.objects.filter(
            status='pending',
            expires_at__isnull=False,
            expires_at__lte=now
        )
    
    @staticmethod
    @transaction.atomic
    def cancel_expired_order(order: Order) -> bool:
        """
        取消超时订单。
        
        将订单状态更新为已取消，将关联机票状态更新为已取消，
        并释放被占用的座位。
        
        Args:
            order: 订单对象
            
        Returns:
            是否取消成功
        """
        locked_order = Order.objects.select_for_update().get(pk=order.pk)
        if (locked_order.status != 'pending' or not locked_order.expires_at
                or locked_order.expires_at > timezone.now()):
            return False

        # 获取订单关联的所有有效机票
        tickets = Ticket.objects.filter(order=locked_order, status='valid')
        
        # 按航班分组统计需要释放的座位数
        flight_seat_counts = {}
        for ticket in tickets:
            flight_id = ticket.flight_id
            if flight_id not in flight_seat_counts:
                flight_seat_counts[flight_id] = 0
            flight_seat_counts[flight_id] += 1
        
        # 释放座位
        for flight_id, count in sorted(flight_seat_counts.items()):
            flight = Flight.objects.get(pk=flight_id)
            InventoryService.release_seats(flight, count)
        
        # 更新机票状态为已取消
        tickets.update(status='canceled', updated_at=timezone.now())
        
        # 更新订单状态为已取消
        locked_order.status = 'canceled'
        locked_order.cancel_reason = '超过支付时限，订单已自动取消'
        locked_order.save(update_fields=['status', 'cancel_reason'])
        from notifications.services import create_timeout_notification
        create_timeout_notification(locked_order.user, locked_order)
        from payments.models import Payment
        Payment.objects.filter(order=locked_order, status='pending').update(
            status='failed', updated_at=timezone.now()
        )
        
        return True
    
    @staticmethod
    def process_all_expired_orders(limit=None) -> dict:
        """
        处理所有超时订单。
        
        Returns:
            {
                'processed': int,  # 成功处理的订单数
                'failed': int,     # 处理失败的订单数
                'errors': list     # 错误信息列表
            }
        """
        result = {
            'processed': 0,
            'failed': 0,
            'errors': []
        }
        
        expired_orders = TimeoutService.get_expired_orders().order_by('expires_at', 'pk')
        if limit is not None:
            expired_orders = expired_orders[:limit]
        
        for order in expired_orders:
            try:
                success = TimeoutService.cancel_expired_order(order)
                if success:
                    result['processed'] += 1
                else:
                    result['failed'] += 1
                    result['errors'].append(
                        f"订单 {order.order_number} 取消失败：状态不允许"
                    )
            except Exception as e:
                result['failed'] += 1
                result['errors'].append(
                    f"订单 {order.order_number} 取消失败：{str(e)}"
                )
        
        return result
    
    @staticmethod
    def get_remaining_time(order: Order) -> int:
        """
        获取订单剩余支付时间（秒）。
        
        Args:
            order: 订单对象
            
        Returns:
            剩余秒数，已超时返回 0
        """
        # 如果订单不是待支付状态，返回 0
        if order.status != 'pending':
            return 0
        
        # 如果没有设置超时时间，返回 0
        if not order.expires_at:
            return 0
        
        now = timezone.now()
        
        # 如果已超时，返回 0
        if order.expires_at <= now:
            return 0
        
        # 计算剩余时间（秒）
        remaining = (order.expires_at - now).total_seconds()
        return max(0, ceil(remaining))


class ReschedulingService:
    """
    改签服务类。
    
    处理机票改签的核心业务逻辑，包括获取可改签航班、计算改签费用和执行改签操作。
    """
    
    # 起飞前最少改签时间（小时）
    MIN_HOURS_BEFORE_DEPARTURE = 2
    
    @staticmethod
    def get_available_flights(ticket: Ticket) -> QuerySet:
        """
        获取可改签的航班列表。
        
        返回与原航班相同航线、尚未起飞且有可用座位的航班。
        
        Args:
            ticket: 原机票对象
            
        Returns:
            可改签航班的 QuerySet
            
        Raises:
            ValidationError: 当机票状态不允许改签时
        """
        # 检查机票状态是否允许改签
        if ticket.status != 'valid' or ticket.checked_in or ticket.order.status not in ('paid', 'completed'):
            raise ValidationError({
                'code': 'RESCHEDULE_INVALID_STATUS',
                'message': '机票状态不允许改签'
            })
        
        original_flight = ticket.flight
        now = timezone.now()
        
        # 检查原航班是否已起飞
        if original_flight.departure_time <= now:
            raise ValidationError({
                'code': 'RESCHEDULE_FLIGHT_DEPARTED',
                'message': '原航班已起飞，无法改签'
            })
        
        # 检查是否在起飞前 2 小时内
        min_departure_time = now + timedelta(
            hours=ReschedulingService.MIN_HOURS_BEFORE_DEPARTURE
        )
        if original_flight.departure_time <= min_departure_time:
            raise ValidationError({
                'code': 'RESCHEDULE_TIME_LIMIT',
                'message': '起飞前2小时内不可改签'
            })
        
        # 查询可改签航班：相同航线、未起飞、有座位、非原航班
        available_flights = Flight.objects.filter(
            departure_city=original_flight.departure_city,
            arrival_city=original_flight.arrival_city,
            departure_time__gt=min_departure_time,
            status__in=['scheduled'],
            available_seats__gt=0
        ).exclude(
            pk=original_flight.pk
        ).order_by('departure_time')
        
        return available_flights
    
    @staticmethod
    def validate_target(ticket, target_flight):
        candidates = ReschedulingService.get_available_flights(ticket)
        if not candidates.filter(pk=target_flight.pk).exists():
            raise ValidationError({
                'code': 'INVALID_TARGET_FLIGHT',
                'message': '请选择同航线且有余票的可改签航班',
            })

    @staticmethod
    def calculate_reschedule_fee(
        ticket: Ticket,
        target_flight: Flight,
        target_cabin_class: str = None
    ) -> Dict[str, Any]:
        """
        计算改签费用。
        
        Args:
            ticket: 原机票
            target_flight: 目标航班
            target_cabin_class: 目标舱位，默认与原机票相同
            
        Returns:
            {
                'original_price': Decimal,      # 原票价
                'new_price': Decimal,           # 新票价
                'price_difference': Decimal,    # 差价（正数需补，负数可退）
                'reschedule_fee': Decimal,      # 改签手续费
                'total_to_pay': Decimal,        # 需支付总额（差价为正时）
                'refund_amount': Decimal        # 可退金额（差价为负时）
            }
        """
        if target_cabin_class is None:
            target_cabin_class = ticket.cabin_class
        
        # 原票价
        original_price = ticket.price
        
        new_price = cabin_fare(target_flight, target_cabin_class)

        # 计算差价
        price_difference = new_price - original_price
        
        # 计算改签手续费（基于原票价）
        rate = SettingsService.get_business_rules()['reschedule_fee_rate']
        reschedule_fee = original_price * Decimal(str(rate))
        reschedule_fee = reschedule_fee.quantize(Decimal('0.01'))
        
        net_amount = price_difference + reschedule_fee
        total_to_pay = max(net_amount, Decimal('0.00'))
        refund_amount = max(-net_amount, Decimal('0.00'))

        return {
            'original_price': original_price,
            'new_price': new_price.quantize(Decimal('0.01')),
            'price_difference': price_difference.quantize(Decimal('0.01')),
            'reschedule_fee': reschedule_fee,
            'total_to_pay': total_to_pay.quantize(Decimal('0.01')),
            'refund_amount': refund_amount.quantize(Decimal('0.01'))
        }
    
    @staticmethod
    @transaction.atomic
    def execute_reschedule(
        ticket: Ticket,
        target_flight: Flight,
        target_seat: str | None = None,
        target_cabin_class: str = None
    ) -> Ticket:
        """
        执行改签操作。
        
        Args:
            ticket: 原机票
            target_flight: 目标航班
            target_seat: 目标座位号
            target_cabin_class: 目标舱位，默认与原机票相同
            
        Returns:
            新机票对象
            
        Raises:
            ValidationError: 改签条件不满足时
        """
        order = Order.objects.select_for_update().get(pk=ticket.order_id)
        locked_ticket = Ticket.objects.select_for_update().get(pk=ticket.pk)
        locked_ticket.order = order
        # 始终按主键顺序锁定两架航班，避免相向改签时互相等待。
        flights = {
            f.pk: f for f in Flight.objects.select_for_update().filter(
                pk__in=[locked_ticket.flight_id, target_flight.pk]
            ).order_by('pk')
        }
        original_flight = flights[locked_ticket.flight_id]
        locked_ticket.flight = original_flight
        if target_flight.pk not in flights:
            raise ValidationError({'code': 'TARGET_FLIGHT_NOT_FOUND', 'message': '目标航班不存在'})
        target_flight = flights[target_flight.pk]
        ReschedulingService.validate_target(locked_ticket, target_flight)
        target_cabin_class = target_cabin_class or locked_ticket.cabin_class
        if not InventoryService.cabin_availability(target_flight)[target_cabin_class]:
            raise ValidationError({'code': 'RESCHEDULE_NO_SEATS', 'message': '目标舱位已售罄'})
        if target_seat is not None:
            target_seat = InventoryService.normalize_seat(target_flight, target_seat, target_cabin_class)
        if target_seat and not InventoryService.check_seat_availability(target_flight, target_seat):
            raise ValidationError({
                'code': 'RESCHEDULE_SEAT_TAKEN',
                'message': '目标座位已被占用'
            })
        fee_info = ReschedulingService.calculate_reschedule_fee(
            locked_ticket, target_flight, target_cabin_class
        )

        if not settings.DEMO_PAYMENTS_ENABLED and (fee_info['total_to_pay'] or fee_info['refund_amount']):
            raise ValidationError({
                'code': 'SETTLEMENT_UNAVAILABLE',
                'message': '该改签需补款或退款，当前未接入支付渠道，原机票已保留',
            })

        # 释放原航班座位
        InventoryService.release_seats(original_flight, 1)
        
        # 预留目标航班座位
        if not InventoryService.reserve_seats(target_flight, 1):
            raise ValidationError({
                'code': 'RESCHEDULE_NO_SEATS',
                'message': '目标航班座位不足'
            })
        
        # 更新原机票状态为已改签
        locked_ticket.status = 'rescheduled'
        locked_ticket.save(update_fields=['status', 'updated_at'])
        
        # 创建新机票
        new_ticket = Ticket.objects.create(
            order=locked_ticket.order,
            flight=target_flight,
            passenger_name=locked_ticket.passenger_name,
            passenger_id_type=locked_ticket.passenger_id_type,
            passenger_id_number=locked_ticket.passenger_id_number,
            seat_number=target_seat,
            cabin_class=target_cabin_class,
            price=fee_info['new_price'],
            status='valid'
        )
        
        # 创建改签记录
        RescheduleLog.objects.create(
            original_ticket=locked_ticket,
            new_ticket=new_ticket,
            original_flight=original_flight,
            new_flight=target_flight,
            price_difference=fee_info['price_difference'],
            reschedule_fee=fee_info['reschedule_fee']
        )
        
        return new_ticket
