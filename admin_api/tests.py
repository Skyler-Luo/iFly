"""管理端与旅客端共用数据的核心流程。"""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from accounts.models import User
from booking.models import Order, Ticket
from flight.models import Flight
from notifications.models import Notification
from payments.models import Payment


class ManagementFlowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(username='manager')
        cls.user = User.objects.create_user(username='旅客')
        cls.departure = timezone.now() + timedelta(hours=10)
        cls.flight = Flight.objects.create(
            flight_number='IF123', departure_city='北京', arrival_city='上海', aircraft_type='A321',
            departure_time=cls.departure, arrival_time=cls.departure + timedelta(hours=2),
            capacity=195, seat_rows=33, seats_per_row=6, available_seats=194, price=800,
        )
        cls.order = Order.objects.create(user=cls.user, status='paid', total_price=880)
        cls.ticket = Ticket.objects.create(
            order=cls.order, flight=cls.flight, price=800, passenger_name='李明',
            passenger_id_number='110101199001011234',
        )
        cls.admin_url = f'/api/admin/flights/{cls.flight.pk}/'
        cls.url = f'/api/flights/{cls.flight.pk}/'

    def test_pricing_and_inventory(self):
        self.client.force_authenticate(self.admin)
        page = self.client.get('/api/admin/flights/', {'page_size': 10, 'search': 'IF123'}).json()
        self.assertEqual(page['count'], 1)
        result = self.client.put(self.admin_url + 'pricing/', {'price': '801.25', 'discount': '0.80'})
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.json()['cabin_fares']['business'], 1602.5)
        self.assertEqual(self.client.get(self.url + 'booking_info/').json()['cabin_price'], 641)
        self.assertEqual(self.client.put(self.admin_url + 'pricing/', {'discount': '1.20'}).status_code, 400)
        self.assertEqual(self.client.patch(self.admin_url, {'capacity': 200}).data['available_seats'], 199)
        self.assertEqual(self.client.delete(self.admin_url).status_code, 400)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.price, Decimal('800.00'))

    def test_account_password_and_private_notification(self):
        self.client.force_authenticate(self.admin)
        data = {'username': '测试乘客', 'password': 'Sample-password-4829'}
        response = self.client.post('/api/admin/users/', data)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn('password', response.data)
        user = User.objects.get(pk=response.data['id'])
        self.assertTrue(user.check_password(data['password']))
        token = Token.objects.get(user=user)
        url = f'/api/admin/users/{user.pk}/'
        self.assertEqual(self.client.patch(url, {'password': 'New-test-pass-9492'}).status_code, 200)
        self.assertFalse(Token.objects.filter(key=token.key).exists())
        notice = {'title': '行程提醒', 'message': '请核对出发日期', 'type': 'flight'}
        self.assertEqual(self.client.post(url + 'send_notification/', notice).status_code, 201)
        self.client.force_authenticate(user)
        messages = self.client.get('/api/notifications/').data['results']
        self.assertEqual([m['message'] for m in messages], [notice['message']])
        self.assertEqual(self.client.get(self.admin_url + 'passengers/').status_code, 403)

    def test_subscription_and_canceled_flight_search(self):
        self.client.force_authenticate(self.user)
        for _ in range(2):
            self.assertTrue(self.client.post(self.url + 'subscription/').data['subscribed'])
        self.assertEqual(self.client.get('/api/flights/', {'subscribed': 'true'}).data['count'], 1)
        self.client.force_authenticate(self.admin)
        for _ in range(2):
            self.assertEqual(self.client.patch(self.admin_url + 'status/', {'status': 'canceled'}).status_code, 200)
        self.assertEqual(Notification.objects.filter(user=self.user, notif_type='flight').count(), 1)
        self.client.force_authenticate(self.user)
        day = timezone.localdate(self.departure)
        params = {'departure_date': day.isoformat(), 'flight_number': 'if123'}
        match = self.client.get('/api/flights/', params).data['results'][0]
        self.assertTrue(match['subscribed'])
        self.assertEqual(match['status'], 'canceled')
        params['departure_date'] = (day + timedelta(days=1)).isoformat()
        self.assertEqual(self.client.get('/api/flights/', params).data['count'], 0)
        self.assertFalse(self.client.delete(self.url + 'subscription/').data['subscribed'])

    def test_manifest_payment_and_order_remarks(self):
        self.client.force_authenticate(self.user)
        url = f'/api/bookings/orders/{self.order.pk}/'
        self.assertEqual(self.client.patch(url, {'remarks': '靠窗座位'}).status_code, 200)
        self.assertEqual(self.client.get(url).data['remarks'], '靠窗座位')
        Payment.objects.create(order=self.order, amount=880, method='wechat', status='success', transaction_id='TEST-42')
        previous = Ticket.objects.create(
            order=self.order, flight=self.flight, price=800, passenger_name='原票', status='rescheduled'
        )
        self.client.force_authenticate(self.admin)
        manifest = self.client.get(self.admin_url + 'passengers/').data['passengers']
        self.assertEqual([p['id'] for p in manifest], [self.ticket.pk])
        self.assertNotIn(self.ticket.passenger_id_number, str(manifest))
        url = f'/api/admin/orders/{self.order.pk}/'
        self.assertEqual(self.client.get(url + 'payment/').data['transaction_id'], 'TEST-42')
        previous.status = 'refunded'
        previous.save()
        self.assertEqual(self.client.post(url + 'refund/').status_code, 400)

    def test_last_row_and_cabin_checkin(self):
        self.client.force_authenticate(self.user)
        seats = self.client.get(self.url + 'seats/', {'cabin_class': 'economy'}).data
        self.assertEqual([s['seat'] for s in seats['seat_map'][-1]], ['33A', '33B', '33C'])
        search = self.client.get('/api/flights/search/', {'cabin_class': 'economy'}).data
        self.assertEqual(search[0]['cabin_seats']['economy'], 140)
        url = f'/api/bookings/tickets/{self.ticket.pk}/checkin/'
        self.assertEqual(self.client.post(url, {'seat_number': '33D'}).status_code, 400)
        self.assertEqual(self.client.post(url, {'seat_number': '1A'}).status_code, 400)
        self.assertEqual(self.client.post(url, {'seat_number': '33C'}).status_code, 200)

    def test_ticket_sales_report(self):
        self.client.force_authenticate(self.admin)
        self.order.total_price = 1760
        self.order.save()
        Ticket.objects.create(order=self.order, flight=self.flight, price=800, passenger_name='同行人')
        Ticket.objects.create(order=self.order, flight=self.flight, price=500, status='refunded', passenger_name='已退票')
        url = '/api/analytics/business-intelligence/'
        day = timezone.localdate(self.order.created_at).isoformat()
        period = {'start_date': day, 'end_date': day}
        result = self.client.post(url + 'multi-dimension/', {
            **period, 'dimensions': ['time', 'route', 'cabin_class', 'user_segment'],
            'metrics': ['revenue', 'avg_price', 'order_count', 'ticket_count']
        }, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        row, = result.data['data']
        self.assertEqual((row['revenue'], row['avg_price'], row['order_count'], row['ticket_count']),
                         (1600, 800, 1, 2))
        self.assertEqual(row['user_segment'], 'new')
        result = self.client.get(url + 'route-analytics/', {**period, 'cost_percent': '80'})
        route, = result.data['route_data']
        self.assertEqual((route['revenue'], route['profit'], route['roi']), (1600, 320, 25))
        trends = self.client.get(url + 'trends/', period)
        self.assertEqual(trends.data['trend_data'][0]['revenue'], 1600)
