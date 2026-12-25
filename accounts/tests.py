import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'iFly.settings')
django.setup()

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from .models import User, Passenger


class UserModelTest(TestCase):
    """测试用户模型"""
    
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpassword123',
            phone='13800138000',
            role='user'
        )
    
    def test_user_creation(self):
        """测试用户创建"""
        self.assertEqual(self.user.username, 'testuser')
        self.assertEqual(self.user.email, 'test@example.com')
        self.assertEqual(self.user.phone, '13800138000')
        self.assertEqual(self.user.role, 'user')
        self.assertTrue(self.user.is_active)
        self.assertFalse(self.user.is_staff)


class PassengerModelTest(TestCase):
    """测试乘客模型"""
    
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpassword123'
        )
        self.passenger = Passenger.objects.create(
            user=self.user,
            name='测试乘客',
            id_card='110101199001011234',
            gender='male',
            birth_date='1990-01-01'
        )
    
    def test_passenger_creation(self):
        """测试乘客创建"""
        self.assertEqual(self.passenger.name, '测试乘客')
        self.assertEqual(self.passenger.id_card, '110101199001011234')
        self.assertEqual(self.passenger.gender, 'male')
        self.assertEqual(str(self.passenger.birth_date), '1990-01-01')
        self.assertEqual(self.passenger.user, self.user)


class UserAPITest(APITestCase):
    """测试用户相关API"""
    
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpassword123',
            phone='13800138000'
        )
        self.client = APIClient()
    
    def test_user_registration(self):
        """测试用户注册"""
        url = reverse('register')
        data = {
            'username': 'newuser',
            'email': 'new@example.com',
            'password': 'newpassword123',
            'password2': 'newpassword123',
            'phone': '13900139000'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(User.objects.count(), 2)
        self.assertEqual(User.objects.get(username='newuser').email, 'new@example.com')
    
    def test_user_login(self):
        """测试用户登录"""
        url = reverse('login')
        data = {
            'username': 'testuser',
            'password': 'testpassword123'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        self.assertIn('user', response.data)
        self.assertEqual(response.data['user']['username'], 'testuser')


    def test_independent_logins_and_revocation(self):
        from rest_framework.test import APIClient
        from .models import LoginSession

        credentials = {'username': 'testuser', 'password': 'testpassword123'}
        sessions_url = reverse('login-sessions')
        clients = [APIClient(), APIClient()]
        for client in clients:
            result = client.post(reverse('login'), credentials, format='json')
            self.assertEqual(result.status_code, 200, result.data)
            client.credentials(HTTP_AUTHORIZATION='Token ' + result.data['token'])
        first, second = clients
        rows = first.get(sessions_url).json()['sessions']
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(r['current'] for r in rows), 1)
        self.assertFalse(any('digest' in row for row in rows))
        other = next(row['id'] for row in rows if not row['current'])
        self.assertEqual(first.delete(reverse('login-session', args=[other])).status_code, 204)
        self.assertEqual(second.get(sessions_url).status_code, 401)
        self.assertEqual(first.get(sessions_url).status_code, 200)
        self.assertEqual(first.post(reverse('logout')).status_code, 200)
        self.assertEqual(first.get(sessions_url).status_code, 401)
        self.assertFalse(LoginSession.objects.filter(user__username=credentials['username']).exists())


class PassengerAPITest(APITestCase):
    """测试乘客API及相关功能"""
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser2',
            email='test2@example.com',
            password='password123',
            role='user'
        )
        self.admin = User.objects.create_user(
            username='adminuser',
            email='admin@example.com',
            password='adminpass',
            role='admin'
        )
        self.passenger = Passenger.objects.create(
            user=self.user,
            name='张三',
            id_card='110101199001011234',
            gender='male',
            birth_date='1990-01-01'
        )
        self.client = APIClient()

    def test_list_passengers(self):
        # 普通用户只能查看自己的乘客信息
        self.client.force_authenticate(user=self.user)
        url = reverse('passenger-list')
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data['results']), 1)

    def test_filter_by_birth_date_range(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('passenger-list')
        resp = self.client.get(url, {'birth_date_after': '1990-01-01', 'birth_date_before': '1991-01-01'})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(any(p['id_card'] == self.passenger.id_card for p in resp.data['results']))

    def test_export_and_import_csv(self):
        # 管理员导出与导入CSV
        self.client.force_authenticate(user=self.admin)
        export_url = reverse('passenger-export-csv')
        resp_export = self.client.get(export_url)
        self.assertEqual(resp_export.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_export['Content-Type'], 'text/csv')

        import io, csv
        f = io.StringIO()
        writer = csv.writer(f)
        writer.writerow(['id','user','name','id_card','passport_number','gender','birth_date','created_at','updated_at'])
        writer.writerow(['', self.user.id, '李四', '110101199001011235', '', 'female', '1995-05-05', '', ''])
        content = f.getvalue().encode('utf-8')
        from django.core.files.uploadedfile import SimpleUploadedFile
        file = SimpleUploadedFile('passengers.csv', content, content_type='text/csv')
        import_url = reverse('passenger-import-csv')
        resp_import = self.client.post(import_url, {'file': file}, format='multipart')
        self.assertEqual(resp_import.status_code, status.HTTP_200_OK)
        self.assertIn('created', resp_import.data)


class UserProfileAPITest(APITestCase):
    """测试用户个人资料API"""
    
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpassword123',
            phone='13800138000'
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_get_profile(self):
        """测试获取个人资料"""
        url = reverse('profile')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'testuser')
        self.assertEqual(response.data['email'], 'test@example.com')

    def test_profile_requires_login(self):
        self.client.force_authenticate(user=None)
        self.client.credentials()
        self.assertEqual(self.client.get(reverse('profile')).status_code, 401)

    def test_invalid_avatar_keeps_existing_profile(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(reverse('profile-update'), {
            'avatar': 'data:image/png;base64,not-an-image', 'real_name': '未保存',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.real_name, '未保存')

    def test_update_profile(self):
        """测试更新个人资料"""
        url = reverse('profile-update')
        data = {
            'email': 'newemail@example.com',
            'phone': '13900139000',
            'real_name': '张三',
            'gender': 'male'
        }
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'newemail@example.com')
        self.assertEqual(self.user.phone, '13900139000')
        self.assertEqual(self.user.real_name, '张三')

    def test_change_password(self):
        """测试修改密码"""
        url = reverse('change-password')
        data = {
            'old_password': 'testpassword123',
            'new_password': 'newpassword456',
            'new_password2': 'newpassword456'
        }
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        
        # 验证新密码可以登录
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('newpassword456'))

    def test_change_password_wrong_old_password(self):
        """测试修改密码时旧密码错误"""
        url = reverse('change-password')
        data = {
            'old_password': 'wrongpassword',
            'new_password': 'newpassword456',
            'new_password2': 'newpassword456'
        }
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('old_password', response.data)

    def test_change_password_mismatch(self):
        """测试修改密码时两次输入不一致"""
        url = reverse('change-password')
        data = {
            'old_password': 'testpassword123',
            'new_password': 'newpassword456',
            'new_password2': 'differentpassword'
        }
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
