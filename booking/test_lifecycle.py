"""通过真实 API 路由验证报价、出票、支付、改签、退款和库存的联动。"""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from flight.models import Flight
from notifications.models import Notification
from payments.models import Payment
from .models import Order, Ticket
from .services import TimeoutService


class LifecycleTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='traveler')
        self.client.force_authenticate(self.user)
        self.flight = self.flight_for('CA101')
        self.data = {
            'flight_id': self.flight.pk, 'cabin_class': 'business', 'total_price': '0.01',
            'passengers': [{'name': '李明', 'id_number': 'P1234567'}],
            'contact_info': {'name': '李明', 'phone': '13800000000', 'email': 'li@example.org'},
        }

    def flight_for(self, number, arrival='上海', price='800.00'):
        return Flight.objects.create(
            flight_number=number, departure_city='北京', arrival_city=arrival,
            departure_time=timezone.now() + timedelta(hours=12),
            arrival_time=timezone.now() + timedelta(hours=14),
            capacity=2, available_seats=2, price=Decimal(price), discount=Decimal('0.90'),
        )

    def book(self):
        response = self.client.post('/api/bookings/orders/', self.data, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.order = Order.objects.get(order_number=response.data['order_number'])
        self.url = f'/api/bookings/orders/{self.order.pk}/'
        self.ticket = self.order.tickets.first()
        self.ticket_url = f'/api/bookings/tickets/{self.ticket.pk}/'

    def pay(self):
        result = self.client.post(self.url + 'pay/', {'payment_method': 'wechat'})
        self.assertEqual(result.status_code, 200, result.data)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'paid')
        self.assertEqual(self.order.payment.amount, self.order.total_price)

    def test_discounted_fare_is_the_same_at_checkout_and_issue(self):
        url = f'/api/flights/{self.flight.pk}/'
        for cabin, fare in [('economy', 720), ('business', 1800), ('first', 2880)]:
            with self.subTest(cabin=cabin):
                params = {'cabin_class': cabin, 'passengers': 2}
                quote = self.client.get(url + 'fare/', params).json()
                info = self.client.get(url + 'booking_info/', params).json()
                self.assertEqual(quote['total_fare'], fare * 2)
                self.assertEqual(info['cabin_price'], fare)
        self.book()
        self.assertEqual(self.ticket.price, 1800)
        self.assertEqual(self.order.total_price, 1880)
        self.pay()
        self.assertEqual(self.client.post(self.url + 'pay/').status_code, 400)
        self.assertEqual(Payment.objects.count(), 1)

    def test_empty_passengers_and_duplicate_seats_leave_inventory_unchanged(self):
        url = '/api/bookings/orders/'
        self.assertEqual(self.client.post(url, {**self.data, 'passengers': []}, format='json').status_code, 400)
        self.data['passengers'].append({'name': '王伟', 'id_number': 'P7654321'})
        self.data['seat_numbers'] = ['5A', '5a']
        self.assertEqual(self.client.post(url, self.data, format='json').status_code, 400)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.available_seats, 2)
        self.assertFalse(Order.objects.exists())

    def test_callback_is_idempotent_and_refund_restores_seat(self):
        self.book()
        data = {'order': self.order.pk, 'method': 'alipay'}
        started = self.client.post('/api/payments/initiate/', data)
        self.assertEqual(started.status_code, 200, started.data)
        url = f"/api/payments/{started.data['payment_id']}/"
        body = {'transaction_id': 'tx1', 'status': 'success'}
        for _ in range(2):
            self.assertEqual(self.client.post(url + 'callback/', body).status_code, 200)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(self.client.post(url + 'refund/').status_code, 200)
        self.assertEqual(self.client.post(url + 'refund/').status_code, 400)
        self.assertEqual(self.client.post(url + 'callback/', body).status_code, 400)
        self.flight.refresh_from_db()
        self.order.refresh_from_db()
        self.ticket.refresh_from_db()
        self.assertEqual(self.flight.available_seats, 2)
        self.assertEqual(self.ticket.status, 'refunded')
        self.assertEqual(self.order.status, 'refunded')
        self.assertEqual(self.order.payment.status, 'refunded')

    def test_expiry_rechecked_after_lock(self):
        self.book()
        Order.objects.filter(pk=self.order.pk).update(expires_at=None)
        self.assertFalse(TimeoutService.cancel_expired_order(self.order))
        self.assertFalse(self.client.get(self.url + 'remaining-time/').data['is_expired'])
        Order.objects.filter(pk=self.order.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.post(self.url + 'pay/').status_code, 400)
        self.assertTrue(TimeoutService.cancel_expired_order(self.order))
        self.assertFalse(TimeoutService.cancel_expired_order(self.order))
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.available_seats, 2)

    def test_one_ticket_refund_keeps_other_ticket_active(self):
        self.data['passengers'].append({'name': '王伟', 'id_number': 'P7654321'})
        self.book()
        self.assertEqual(self.order.total_price, 3760)
        self.pay()
        self.assertEqual(self.client.post(self.ticket_url + 'refund/').status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'paid')
        self.assertEqual(self.order.tickets.filter(status='valid').count(), 1)
        self.assertEqual(self.client.post(self.url + 'cancel/').status_code, 200)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.available_seats, 2)
        self.assertEqual(self.flight.status, 'scheduled')
        self.assertEqual(Payment.objects.get().status, 'refunded')

    def test_checkin_post_enforces_payment_window_and_valid_seat(self):
        self.book()
        url = self.ticket_url + 'checkin/'
        seat = {'seat_number': '5a'}
        self.assertEqual(self.client.post(url, seat).status_code, 400)
        self.pay()
        self.assertEqual(self.client.post(url).status_code, 400)
        for hours in (25, 1):
            with patch('booking.views.timezone.now', return_value=self.flight.departure_time - timedelta(hours=hours)):
                self.assertEqual(self.client.post(url, seat).status_code, 400)
        self.assertEqual(self.client.post(url, seat).status_code, 200)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.seat_number, '5A')
        self.assertEqual(self.client.post(self.url + 'cancel/').status_code, 400)

    def test_reschedule_without_seat_and_net_refund(self):
        self.book()
        self.pay()
        target = self.flight_for('CA102', price='700')
        url = self.ticket_url + 'reschedule/'
        data = {'target_flight_id': target.pk}
        preview = self.client.post(url + 'preview/', data)
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data['fee_info']['refund_amount'], '135.00')
        self.assertEqual(preview.data['fee_info']['total_to_pay'], '0.00')
        result = self.client.post(url, data)
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data['original_ticket']['status'], 'rescheduled')
        self.assertIsNone(result.data['new_ticket']['seat_number'])
        self.assertEqual(self.client.post(url, data).status_code, 400)
        self.assertEqual(Ticket.objects.filter(status='valid').count(), 1)
        self.assertTrue(Notification.objects.filter(title='机票改签成功').exists())
        self.flight.refresh_from_db()
        target.refresh_from_db()
        self.assertEqual((self.flight.available_seats, target.available_seats), (2, 1))

    def test_preview_and_execution_reject_ineligible_flights(self):
        self.book()
        self.pay()
        other = self.flight_for('CA103', arrival='广州')
        for target in (self.flight, other):
            for action in ('reschedule/preview/', 'reschedule/'):
                result = self.client.post(self.ticket_url + action, {'target_flight_id': target.pk})
                self.assertEqual(result.status_code, 400)
        self.assertEqual(Ticket.objects.count(), 1)

    def test_admin_refund_updates_paid_order_and_payment(self):
        self.book()
        self.pay()
        admin = User.objects.create_user(username='staff', is_staff=True)
        self.client.force_authenticate(admin)
        url = f'/api/admin/orders/{self.order.pk}/'
        self.assertEqual(self.client.patch(url + 'status/', {'status': 'completed'}).status_code, 200)
        self.assertEqual(self.client.post(url + 'refund/', {'amount': '0.01'}).status_code, 400)
        self.assertEqual(self.client.post(url + 'refund/').status_code, 200)
        self.assertEqual(Payment.objects.get().status, 'refunded')
        self.assertEqual(Ticket.objects.get().status, 'refunded')

    def test_search_rejects_bad_filters_and_list_honors_date_range(self):
        url = '/api/flights/'
        response = self.client.get(url, {'departure_time_after': (timezone.now() + timedelta(days=1)).isoformat()})
        self.assertEqual(response.data['count'], 0)
        for key in ('departure_date', 'min_price', 'max_price', 'available_seats'):
            self.assertEqual(self.client.get(url + 'search/', {key: 'invalid'}).status_code, 400)

    def test_invalid_seat_cannot_reserve_inventory(self):
        self.data['seat_numbers'] = ['999Z']
        response = self.client.post('/api/bookings/orders/', self.data, format='json')
        self.assertEqual(response.status_code, 400)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.available_seats, 2)

    def test_order_update_only_changes_contact_fields(self):
        self.book()
        response = self.client.patch(self.url, {'contact_name': '张明', 'total_price': '10.00'})
        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.contact_name, '张明')
        self.assertEqual(self.order.total_price, 1880)

    def test_order_date_filters_and_client_page_size(self):
        self.book()
        old = Order.objects.create(user=self.user, total_price=100)
        Order.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=3))
        url = '/api/bookings/orders/'
        today = timezone.localdate().isoformat()
        page = self.client.get(url, {'page_size': 1}).data
        self.assertEqual(page['count'], 2)
        self.assertEqual(len(page['results']), 1)
        self.assertIsNotNone(page['next'])
        result = self.client.get(url, {'start_date': today, 'end_date': today}).data
        self.assertEqual([o['id'] for o in result['results']], [self.order.pk])

    def test_order_response_masks_short_documents(self):
        self.book()
        data = self.client.get(self.url).data
        self.assertEqual(data['passengers'][0]['id_number'], '********')
        self.assertEqual(data['tickets'][0]['passenger_id_number'], '********')
        self.assertEqual(data['tickets'][0]['passenger_info']['id_card'], '********')

    def test_business_rules_drive_payment_checkin_and_fees(self):
        admin = User.objects.create_user(username='manager', is_staff=True)
        self.client.force_authenticate(admin)
        url = '/api/admin/settings/business/'
        rules = {'payment_timeout_minutes': 45, 'checkin_hours_before': 6,
                 'refund_fee_rate': 0.2, 'reschedule_fee_rate': 0.1}
        self.assertEqual(self.client.put(url, rules, format='json').status_code, 200)
        self.assertEqual(self.client.put(url, {'refund_fee_rate': 2}, format='json').status_code, 400)
        self.client.force_authenticate(self.user)
        self.book()
        self.assertAlmostEqual((self.order.expires_at - self.order.created_at).total_seconds(), 2700, delta=2)
        self.pay()
        self.assertEqual(self.client.get(self.ticket_url + 'checkin_info/').status_code, 400)
        target = self.flight_for('CA202')
        preview = self.client.post(self.ticket_url + 'reschedule/preview/', {'target_flight_id': target.pk})
        self.assertEqual(preview.data['fee_info']['reschedule_fee'], '180.00')
        self.assertEqual(self.client.get(self.ticket_url).json()['refund_fee'], 360)
        self.assertEqual(self.client.post(self.ticket_url + 'refund/').status_code, 200)
        self.assertTrue(Notification.objects.filter(message__contains='1440.00').exists())
