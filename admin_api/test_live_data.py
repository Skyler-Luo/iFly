"""跨页面共享数据的核心流程，使用 Django 隔离测试库。"""
from datetime import timedelta
from decimal import Decimal
from io import StringIO
import csv

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from booking.models import Order, Ticket
from core.models import SystemLog
from flight.models import Flight
from payments.models import Payment


@override_settings(DEMO_PAYMENTS_ENABLED=True)
class LiveDataTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_superuser(username='manager')
        cls.user = User.objects.create_user(username='passenger')
        cls.departure = (timezone.now() + timedelta(hours=10)).replace(microsecond=0)
        cls.flight = Flight.objects.create(
            flight_number='IF510', departure_city='北京', arrival_city='上海', aircraft_type='A320',
            departure_time=cls.departure, arrival_time=cls.departure + timedelta(hours=2),
            capacity=120, available_seats=120, seat_rows=20, seats_per_row=6, price=800
        )

    def book(self, count=1):
        return self.client.post('/api/bookings/orders/', {
            'flight_id': self.flight.pk, 'cabin_class': 'economy',
            'passengers': [{'name': f'旅客{i}', 'id_type': 'passport', 'id_number': f'PA123456{i}'}
                           for i in range(count)],
            'contact_info': {'name': '联系人', 'phone': '13000000000', 'email': 'person@example.org'}
        }, format='json')

    def test_schedule_preview_rollback_and_live_recommendation(self):
        self.client.force_authenticate(self.manager)
        flight = self.flight
        Flight.objects.filter(pk=flight.pk).update(available_seats=117)
        url = '/api/admin/flights/import_csv/'

        def upload(days, preview=False):
            output = StringIO()
            writer = csv.writer(output)
            writer.writerow(['flight_number', 'departure_city', 'arrival_city', 'departure_time',
                             'arrival_time', 'price', 'capacity', 'aircraft_type', 'gate'])
            for day in days:
                start = self.departure + timedelta(days=day)
                writer.writerow(['IF510', '北京', '上海', start.isoformat(), (start + timedelta(hours=2)).isoformat(),
                                 '780.50', 120, 'A320', 'C05'])
            file = SimpleUploadedFile('schedule.csv', output.getvalue().encode('utf-8-sig'))
            return self.client.post(url, {'file': file, 'preview': preview}, format='multipart')

        preview = upload([0, 1], True)
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual((preview.data['updated'], preview.data['created']), (1, 1))
        self.assertEqual(Flight.objects.count(), 1)
        self.assertEqual(upload([0, 1, 1]).status_code, 400)
        self.assertEqual(Flight.objects.count(), 1)
        flight.refresh_from_db()
        self.assertEqual(flight.price, 800)
        self.assertEqual(upload([0, 1]).status_code, 200)
        flight.refresh_from_db()
        self.assertEqual((flight.available_seats, flight.gate), (117, 'C05'))
        self.assertEqual(Flight.objects.count(), 2)
        Flight.objects.filter(pk=flight.pk).update(status='full', available_seats=0)
        self.client.force_authenticate(None)
        rows = self.client.get('/api/analytics/recommendations/routes/').json()['recommendations']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['date'], timezone.localdate(self.departure + timedelta(days=1)).isoformat())
        self.assertEqual((rows[0]['cabin_class'], rows[0]['fare']), ('economy', '780.50'))
        Flight.objects.exclude(pk=flight.pk).update(status='canceled')
        self.assertEqual(self.client.get('/api/analytics/recommendations/routes/').json()['total'], 0)

    def test_config_and_demo_payment_guard_refund(self):
        self.client.force_authenticate(self.manager)
        response = self.client.put('/api/admin/settings/business/', {'max_passengers_per_order': 1}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.client.get('/api/core/site/').json()['max_passengers_per_order'], 1)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.book(2).status_code, 400)
        self.assertEqual(self.book().status_code, 201)
        order = Order.objects.get()
        self.assertEqual(sum(Decimal(r['amount']) for r in order.price_details), order.total_price)
        pay_url = f'/api/bookings/orders/{order.pk}/pay/'
        with override_settings(DEMO_PAYMENTS_ENABLED=False):
            self.assertEqual(self.client.post(pay_url, {'payment_method': 'wechat'}).status_code, 400)
            self.assertFalse(Payment.objects.exists())
        self.assertEqual(self.client.post(pay_url, {'payment_method': 'wechat'}).data['status'], 'paid')
        self.assertTrue(Payment.objects.get().transaction_id.startswith('DEMO-'))
        ticket = order.tickets.get()
        refund_url = f'/api/bookings/tickets/{ticket.pk}/refund/'
        with override_settings(DEMO_PAYMENTS_ENABLED=False):
            self.assertEqual(self.client.post(refund_url).status_code, 400)
        self.assertEqual(self.client.post(refund_url, {'reason': '行程变更'}).status_code, 200)
        ticket.refresh_from_db()
        self.assertEqual((ticket.refund_reason, ticket.refunded_amount), ('行程变更', 760))
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.available_seats, 120)

    def test_expired_order_releases_stock_once(self):
        from core.middleware import FlightStatusUpdateMiddleware
        self.client.force_authenticate(self.user)
        self.assertEqual(self.book().status_code, 201)
        order = Order.objects.get()
        Order.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        FlightStatusUpdateMiddleware._last_update = None
        self.client.get('/api/flights/search/')
        order.refresh_from_db()
        self.assertEqual(order.status, 'canceled')
        self.assertEqual(order.tickets.get().status, 'canceled')
        self.assertEqual(self.client.get(f'/api/bookings/orders/{order.pk}/').data['status'], 'canceled')
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.available_seats, 120)

    def test_owner_checkin_contact_and_gate_updates(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.book().status_code, 201)
        ticket = Ticket.objects.get()
        Order.objects.update(status='paid')
        url = '/api/bookings/tickets/search-for-checkin/'
        data = {'ticket_number': ticket.ticket_number, 'id_number': 'pa1234560',
                'flight_number': 'if510', 'passenger_name': '旅客0', 'phone': '13000000000'}
        self.client.force_authenticate(User.objects.create_user(username='other'))
        self.assertEqual(self.client.post(url, data).status_code, 404)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post(url, dict(data, phone='13000000001')).status_code, 404)
        self.assertEqual(self.client.post(url, data).data['ticket_id'], ticket.pk)
        base = f'/api/bookings/tickets/{ticket.pk}/'
        self.assertEqual(self.client.post(base + 'checkin/', {'seat_number': '11A'}).status_code, 200)
        self.client.force_authenticate(self.manager)
        result = self.client.patch(f'/api/admin/flights/{self.flight.pk}/', {
            'gate': 'B12', 'departure_airport_code': 'pkx', 'departure_airport': '大兴国际机场',
            'departure_terminal': 'T1',
        }, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        self.client.force_authenticate(self.user)
        info = self.client.get(base + 'boarding-pass/').data['boarding_pass']
        self.assertEqual((info['gate'], info['departure_city_code']), ('B12', 'PKX'))
        self.assertEqual(info['departure_airport'], '大兴国际机场 T1')
        self.assertIsNone(info['boarding_time'])
        self.assertFalse(SystemLog.objects.filter(detail__contains=data['phone']).exists())

    def test_sales_and_activity_from_recorded_events(self):
        self.client.get('/api/flights/search/')
        self.client.force_authenticate(self.user)
        self.client.get(f'/api/flights/{self.flight.pk}/booking_info/')
        self.assertEqual(self.book(2).status_code, 201)
        order = Order.objects.get()
        Order.objects.update(status='paid', paid_at=timezone.now())
        Ticket.objects.filter(pk=order.tickets.first().pk).update(status='refunded')
        self.client.force_authenticate(self.manager)
        today = timezone.localdate().isoformat()
        dates = {'start_date': today, 'end_date': today}
        overview = self.client.get('/api/analytics/overview/', {'period': 'day'}).json()
        self.assertEqual(overview['stats']['revenue'], 800)
        self.assertEqual(overview['bookingConversion'], {'viewed': 1, 'booked': 1, 'rate': 100})
        activity = self.client.get('/api/analytics/realtime/').json()
        self.assertEqual(sum(activity['history']['searches_per_minute']), 1)
        self.assertEqual(activity['current']['conversion_rate'], 100)
        revenue = self.client.get('/api/analytics/revenue/', dict(dates, cabin_class='business')).json()
        self.assertEqual(revenue['total_revenue'], 0)
        report = self.client.get('/api/analytics/business-intelligence/', dates).json()
        self.assertEqual(report['advance_booking'][0]['count'], 1)
        start = timezone.now() - timedelta(hours=2)
        updated = self.client.patch(f'/api/admin/flights/{self.flight.pk}/', {
            'departure_time': start.isoformat(), 'actual_departure_time': (start + timedelta(minutes=5)).isoformat()
        }, format='json')
        self.assertEqual(updated.status_code, 200, updated.data)
        punctuality = self.client.get('/api/analytics/flights/').json()['punctuality']
        self.assertEqual((punctuality['delayed'], punctuality['rate']), (1, 0))
