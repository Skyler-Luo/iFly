"""
航班管理模块的数据模型。

本模块定义了航班相关的数据模型，包括航班信息、座位布局、状态管理等。
"""
from django.conf import settings
from django.db import models


class Flight(models.Model):
    """
    航班信息模型。

    存储航班的基本信息，包括航班号、出发/到达城市、时间、票价、座位等。
    支持航班状态管理和座位布局配置。
    """
    FLIGHT_STATUS_CHOICES = [
        ('scheduled', '已计划'),
        ('full', '已满'),
        ('departed', '已起飞'),
        ('canceled', '已取消'),
    ]
    flight_number = models.CharField(max_length=10, verbose_name='航班号')
    airline_name = models.CharField(max_length=50, verbose_name='航空公司', default='')
    departure_city = models.CharField(max_length=50, verbose_name='出发城市')
    arrival_city = models.CharField(max_length=50, verbose_name='到达城市')
    departure_time = models.DateTimeField(verbose_name='起飞时间')
    arrival_time = models.DateTimeField(verbose_name='到达时间')
    departure_airport = models.CharField(max_length=80, blank=True, default='', verbose_name='出发机场')
    arrival_airport = models.CharField(max_length=80, blank=True, default='', verbose_name='到达机场')
    departure_airport_code = models.CharField(max_length=3, blank=True, default='', verbose_name='出发机场三字码')
    arrival_airport_code = models.CharField(max_length=3, blank=True, default='', verbose_name='到达机场三字码')
    departure_terminal = models.CharField(max_length=16, blank=True, default='', verbose_name='出发航站楼')
    arrival_terminal = models.CharField(max_length=16, blank=True, default='', verbose_name='到达航站楼')
    boarding_time = models.DateTimeField(null=True, blank=True, verbose_name='登机时间')
    actual_departure_time = models.DateTimeField(null=True, blank=True, verbose_name='实际起飞时间')
    actual_arrival_time = models.DateTimeField(null=True, blank=True, verbose_name='实际到达时间')
    gate = models.CharField(max_length=10, blank=True, default='', verbose_name='登机口')
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='票价')
    discount = models.DecimalField(
        max_digits=3, decimal_places=2, default=1.0, verbose_name='折扣率'
    )
    capacity = models.IntegerField(verbose_name='总座位数')
    available_seats = models.IntegerField(verbose_name='剩余座位数')
    status = models.CharField(
        max_length=20,
        choices=FLIGHT_STATUS_CHOICES,
        default='scheduled',
        verbose_name='航班状态'
    )
    aircraft_type = models.CharField(max_length=50, verbose_name='飞机型号')
    # 座位布局设置：排数和每排座位数
    seat_rows = models.IntegerField(default=0, verbose_name='座位排数')
    seats_per_row = models.IntegerField(default=0, verbose_name='每排座位数')
    direct_flight = models.BooleanField(null=True, blank=True, verbose_name='是否直飞')
    is_international = models.BooleanField(default=False, verbose_name='是否国际航班')
    meal_service = models.BooleanField(default=True, verbose_name='提供餐食')
    baggage_allowance = models.IntegerField(default=20, verbose_name='行李额度(kg)')
    wifi = models.BooleanField(default=False, verbose_name='提供WiFi')
    power_outlet = models.BooleanField(default=False, verbose_name='提供电源插座')
    entertainment = models.BooleanField(default=False, verbose_name='提供娱乐系统')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    def __str__(self):
        return f"{self.flight_number}: {self.departure_city} -> {self.arrival_city}"

    class Meta:
        verbose_name = '航班'
        verbose_name_plural = '航班'
        constraints = [
            models.UniqueConstraint(fields=['flight_number', 'departure_time'], name='unique_flight_departure')
        ]
        indexes = [
            models.Index(fields=['departure_city', 'arrival_city', 'departure_time']),
            models.Index(fields=['status', 'departure_time']),
            models.Index(fields=['departure_time']),
            models.Index(fields=['price']),
        ]


class FlightSubscription(models.Model):
    """用户主动订阅航班的站内变动提醒。"""

    flight = models.ForeignKey(Flight, on_delete=models.CASCADE, related_name='subscriptions')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='flight_subscriptions')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'flight'], name='unique_user_flight_subscription'),
        ]
