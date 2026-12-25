"""模拟支付与订单状态变更。所有写操作先锁订单，再处理支付记录和库存。"""
from collections import Counter
from uuid import uuid4

from django.conf import settings

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from booking.models import Order, Ticket
from booking.services import InventoryService
from core.services import SettingsService
from flight.models import Flight
from flight.pricing import refund_fee
from notifications.services import (
    create_order_notification, create_payment_notification, create_refund_notification,
)
from .models import Payment


def ensure_demo_payments():
    if not settings.DEMO_PAYMENTS_ENABLED:
        raise ValidationError({'detail': '当前环境尚未接入支付渠道，无法处理收款或退款'})


def _check_pending(order):
    if order.status != 'pending':
        raise ValidationError({'detail': '订单状态不允许支付'})
    if order.expires_at and order.expires_at <= timezone.now():
        raise ValidationError({'detail': '订单已超时，无法支付'})
    if order.tickets.filter(status='valid').exclude(
        flight__status__in=['scheduled', 'full'], flight__departure_time__gt=timezone.now()
    ).exists():
        raise ValidationError({'detail': '航班已取消或起飞，无法支付'})


@transaction.atomic
def initiate_payment(order, method):
    ensure_demo_payments()
    order = Order.objects.select_for_update().get(pk=order.pk)
    _check_pending(order)
    payment, _ = Payment.objects.select_for_update().get_or_create(
        order=order, defaults={'method': method, 'amount': order.total_price}
    )
    if payment.status not in ('pending', 'failed'):
        raise ValidationError({'detail': '支付记录状态异常'})
    payment.method = method
    payment.amount = order.total_price
    payment.status = 'pending'
    payment.save(update_fields=['method', 'amount', 'status', 'updated_at'])
    return payment


@transaction.atomic
def pay_order(order, method=None, transaction_id=None):
    ensure_demo_payments()
    order = Order.objects.select_for_update().get(pk=order.pk)
    payment = Payment.objects.select_for_update().filter(order=order).first()
    if transaction_id and payment and payment.status == 'success' and payment.transaction_id == transaction_id:
        return order
    _check_pending(order)
    if payment and payment.status != 'pending':
        raise ValidationError({'detail': '支付记录状态异常'})
    method = method or (payment.method if payment else order.payment_method)
    if method:
        if not isinstance(method, str) or method not in dict(Payment.PAY_METHOD_CHOICES):
            raise ValidationError({'detail': '不支持的支付方式'})
        Payment.objects.update_or_create(order=order, defaults={
            'method': method, 'amount': order.total_price,
            'status': 'success', 'transaction_id': transaction_id or 'DEMO-' + uuid4().hex,
        })
    order.payment_method = method
    order.status = 'paid'
    order.paid_at = timezone.now()
    order.save(update_fields=['status', 'paid_at', 'payment_method'])
    create_payment_notification(order.user, order, 'success')
    return order


@transaction.atomic
def cancel_order(order, *, refund=False, amount=None, ticket_id=None, reason=''):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if refund or order.status == 'paid':
        ensure_demo_payments()
    allowed = ('paid', 'completed') if refund else ('pending', 'paid')
    if order.status not in allowed:
        raise ValidationError({'detail': '订单状态不允许取消或退款'})
    if amount is not None and amount != order.total_price:
        raise ValidationError({'detail': '仅支持整单全额退款'})
    tickets = Ticket.objects.select_for_update().filter(order=order)
    if ticket_id is not None:
        tickets = tickets.filter(pk=ticket_id)
    elif refund and tickets.filter(status='refunded').exists():
        raise ValidationError({'detail': '订单已部分退票，请对剩余机票逐张办理退票'})
    if tickets.filter(status='used').exists() or tickets.filter(status='valid', checked_in=True).exists():
        raise ValidationError({'detail': '已使用或已值机的机票不可退票'})
    valid = tickets.filter(status='valid')
    counts = Counter(valid.values_list('flight_id', flat=True))
    if ticket_id is not None and not counts:
        raise ValidationError({'detail': '机票不可退票'})
    refund_amount = order.total_price
    if ticket_id is not None:
        price = valid.get().price
        rate = SettingsService.get_business_rules()['refund_fee_rate']
        refund_amount = price - refund_fee(price, rate)
    ticket_status = 'canceled' if order.status == 'pending' else 'refunded'
    details = {}
    if ticket_id is not None:
        details = {'refund_reason': reason, 'refunded_amount': refund_amount}
    valid.update(status=ticket_status, updated_at=timezone.now(), **details)
    for flight in Flight.objects.filter(pk__in=counts).order_by('pk'):
        InventoryService.release_seats(flight, counts[flight.pk])

    if ticket_id is not None and order.tickets.filter(status__in=['valid', 'used']).exists():
        create_refund_notification(order.user, order, 'completed', refund_amount)
        return order

    order.status = 'refunded' if refund else 'canceled'
    if not refund:
        order.cancel_reason = reason
    order.save(update_fields=['status', 'cancel_reason'])
    Payment.objects.filter(order=order, status='success').update(
        status='refunded', updated_at=timezone.now()
    )
    Payment.objects.filter(order=order, status='pending').update(
        status='failed', updated_at=timezone.now()
    )
    if refund:
        create_refund_notification(order.user, order, 'completed', refund_amount)
    else:
        create_order_notification(order.user, order, 'canceled')
    return order


@transaction.atomic
def change_order_status(order, target):
    if target == 'canceled':
        return cancel_order(order)
    if target == 'refunded':
        return cancel_order(order, refund=True)
    if target == 'paid':
        return pay_order(order)
    order = Order.objects.select_for_update().get(pk=order.pk)
    if target != 'completed' or order.status != 'paid':
        raise ValidationError({'detail': '订单状态变更无效'})
    order.status = target
    order.save(update_fields=['status'])
    create_order_notification(order.user, order, target)
    return order
