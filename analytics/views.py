import datetime
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Sum, Count, Avg, F, Q
from django.db.models.functions import TruncMonth
from django.utils.timezone import localdate, make_aware
from rest_framework import permissions, serializers
from rest_framework.response import Response

from rest_framework.views import APIView

from accounts.permissions import is_app_admin, IsAdminUser

from accounts.models import User
from booking.models import Order, Ticket
from flight.models import Flight
from . import reporting
from .reporting import sales_period
from .services import ticket_sales


class AnalyticsOverview(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response({**reporting.overview(request.query_params), 'can_manage_settings': request.user.is_staff})


class FlightAnalytics(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(reporting.flight_report(request.query_params))


class RevenueAnalytics(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(reporting.revenue_report(request.query_params))


class BusinessIntelligence(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        start, end = sales_period(request.query_params)
        tickets = reporting.sold_tickets(start, end)
        user_stats = tickets.values('order__user_id').annotate(
            total_spent=Sum('price'), order_count=Count('order_id', distinct=True)
        ).aggregate(avg_value=Avg('total_spent'), avg_orders=Avg('order_count'))
        days = (7, 14, 30, 60, 90)
        lead_times = tickets.filter(flight__departure_time__gt=F('order__created_at')).aggregate(
            total=Count('pk'), **{
                str(day): Count('pk', filter=Q(
                    flight__departure_time__lte=F('order__created_at') + datetime.timedelta(days=day)
                )) for day in days
            }
        )
        return Response({
            'user_stats': user_stats,
            'conversion_rate': reporting.booking_conversion(start, end),
            'advance_booking': [{'days': day, 'count': lead_times[str(day)],
                                 'percentage': reporting.percent(lead_times[str(day)], lead_times['total'])}
                                for day in days]
        })


class DataVisualization(APIView):
    """数据可视化接口，仅管理员可访问"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
            
        start, end = sales_period(request.query_params)
        tickets = reporting.sold_tickets(start, end)
        flights = reporting.within(Flight.objects.exclude(status='canceled'), 'departure_time', start, end)
        # 各个城市出发/到达的航班数
        city_flights = {}
        departures = flights.values('departure_city').annotate(count=Count('id'))
        arrivals = flights.values('arrival_city').annotate(count=Count('id'))
        
        for city in departures:
            if city['departure_city'] not in city_flights:
                city_flights[city['departure_city']] = {'departures': 0, 'arrivals': 0}
            city_flights[city['departure_city']]['departures'] = city['count']
            
        for city in arrivals:
            if city['arrival_city'] not in city_flights:
                city_flights[city['arrival_city']] = {'departures': 0, 'arrivals': 0}
            city_flights[city['arrival_city']]['arrivals'] = city['count']
            
        # 转换为列表格式
        city_data = []
        for city, data in city_flights.items():
            city_data.append({
                'city': city,
                'departures': data['departures'],
                'arrivals': data['arrivals'],
                'total': data['departures'] + data['arrivals']
            })
        city_data.sort(key=lambda x: x['total'], reverse=True)
        
        # 按舱位等级销售分布 - 从 Ticket.cabin_class 聚合计算真实数据
        cabin_class_labels = {
            'economy': '经济舱',
            'business': '商务舱',
            'first': '头等舱'
        }
        cabin_data = tickets.values('cabin_class').annotate(
            count=Count('id'),
            revenue=Sum('price')
        )
        cabin_distribution = []
        for item in cabin_data:
            cabin_distribution.append({
                'cabin_class': cabin_class_labels.get(item['cabin_class'], item['cabin_class']),
                'count': item['count'],
                'revenue': float(item['revenue']) if item['revenue'] else 0
            })
        
        bands = {
            '0-500元': Q(price__lt=500),
            '500-1000元': Q(price__gte=500, price__lt=1000),
            '1000-1500元': Q(price__gte=1000, price__lt=1500),
            '1500-2000元': Q(price__gte=1500, price__lt=2000),
            '2000元以上': Q(price__gte=2000)
        }
        counts = tickets.aggregate(**{
            f'band_{index}': Count('pk', filter=condition) for index, condition in enumerate(bands.values())
        })
        ticket_price_ranges = [{'name': name, 'value': counts[f'band_{i}']} for i, name in enumerate(bands)]
        methods = (tickets.exclude(order__payment_method__isnull=True).exclude(order__payment_method='')
                   .values('order__payment_method').annotate(value=Count('order_id', distinct=True)))
        payment_methods = [{'name': item['order__payment_method'], 'value': item['value']} for item in methods]

        return Response({
            'city_data': city_data[:10],  # 只返回前10个城市
            'cabin_distribution': cabin_distribution,
            'ticket_price_ranges': ticket_price_ranges,
            'payment_methods': payment_methods
        })

class SystemLog(APIView):
    """系统日志接口，仅管理员可访问
    
    从 Django 日志文件读取真实日志记录。
    
    参数:
    - level: 日志级别筛选 (INFO, WARNING, ERROR)
    - start_date: 开始日期 (YYYY-MM-DD)
    - end_date: 结束日期 (YYYY-MM-DD)
    - limit: 返回数量限制 (默认 100)
    
    日志文件格式: LEVEL YYYY-MM-DD HH:MM:SS,mmm source PID TID message
    """
    permission_classes = [permissions.IsAuthenticated]
    
    # 日志文件路径
    LOG_FILE_PATH = 'logs/django.log'
    
    # 支持的日志级别
    SUPPORTED_LEVELS = ['INFO', 'WARNING', 'ERROR']
    
    # 默认返回数量
    DEFAULT_LIMIT = 100
    
    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        # 获取筛选参数
        level = request.query_params.get('level')
        start_date = request.query_params.get('start_date')
        end_date = request.query_params.get('end_date')
        limit = request.query_params.get('limit', self.DEFAULT_LIMIT)
        
        try:
            limit = int(limit)
            if limit <= 0:
                limit = self.DEFAULT_LIMIT
        except (ValueError, TypeError):
            limit = self.DEFAULT_LIMIT
        
        limit = min(limit, 1000)

        # 验证日志级别参数
        if level and level.upper() not in self.SUPPORTED_LEVELS:
            level = None
        elif level:
            level = level.upper()
        
        # 解析日期参数
        parsed_start_date = None
        parsed_end_date = None
        
        if start_date:
            try:
                parsed_start_date = datetime.datetime.strptime(start_date, '%Y-%m-%d').date()
            except ValueError:
                pass
        
        if end_date:
            try:
                parsed_end_date = datetime.datetime.strptime(end_date, '%Y-%m-%d').date()
            except ValueError:
                pass
        
        # 读取并解析日志文件
        logs, message = self._read_log_file(level, parsed_start_date, parsed_end_date, limit)
        
        response_data = {
            'logs': logs,
            'total': len(logs)
        }
        
        if message:
            response_data['message'] = message
        
        return Response(response_data)
    
    def _read_log_file(self, level=None, start_date=None, end_date=None, limit=100):
        """从日志文件读取并解析日志记录
        
        Args:
            level: 日志级别筛选
            start_date: 开始日期
            end_date: 结束日期
            limit: 返回数量限制
            
        Returns:
            tuple: (日志列表, 消息)
        """
        import os
        from django.conf import settings
        
        log_file_path = os.path.join(settings.BASE_DIR, self.LOG_FILE_PATH)
        
        # 检查日志文件是否存在
        if not os.path.exists(log_file_path):
            return [], '日志文件不存在'
        
        logs = []
        
        try:
            with open(log_file_path, 'r', encoding='utf-8', errors='replace') as f:
                from collections import deque

                # 文件可能很大，只保留符合条件的最近 limit 条。
                latest = deque(maxlen=limit)
                for line in f:
                    entry = self._parse_log_line(line.strip())
                    if not entry or (level and entry['level'] != level):
                        continue
                    day = entry['timestamp'][:10]
                    if (start_date and day < start_date.isoformat()) or (end_date and day > end_date.isoformat()):
                        continue
                    latest.append(entry)
                logs = list(reversed(latest))

            return logs, None
            
        except IOError:
            return [], '读取日志文件失败'
    
    def _parse_log_line(self, line):
        """解析单行日志
        
        日志格式: LEVEL YYYY-MM-DD HH:MM:SS,mmm source PID TID message
        
        Args:
            line: 日志行字符串
            
        Returns:
            dict: 解析后的日志条目，解析失败返回 None
        """
        if not line:
            return None
        
        # 尝试解析日志行
        # 格式: LEVEL YYYY-MM-DD HH:MM:SS,mmm source PID TID message
        parts = line.split(' ', 6)
        
        if len(parts) < 5:
            return None
        
        level = parts[0]
        
        # 验证日志级别
        if level not in self.SUPPORTED_LEVELS:
            return None
        
        try:
            # 解析日期和时间
            date_str = parts[1]
            time_str = parts[2]
            timestamp = f"{date_str}T{time_str.replace(',', '.')}"
            
            # 解析来源
            source = parts[3] if len(parts) > 3 else 'unknown'
            
            # 解析消息（剩余部分）
            # 跳过 PID 和 TID
            if len(parts) >= 7:
                message = parts[6]
            elif len(parts) >= 6:
                message = parts[5]
            else:
                message = ' '.join(parts[4:]) if len(parts) > 4 else ''
            
            return {
                'timestamp': timestamp,
                'level': level,
                'message': message,
                'source': source
            }
            
        except (IndexError, ValueError):
            return None

class SalesTrend(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        unit = reporting.time_unit(request.query_params)
        tickets = reporting.sold_tickets(*sales_period(request.query_params))
        return Response({'sales_trend': reporting.revenue_trend(tickets, unit), 'time_unit': unit})


class UserAnalytics(APIView):
    """用户分析接口"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        # 用户年龄分布 - 从 Passenger.birth_date 计算真实年龄
        from accounts.models import Passenger
        
        today = localdate()

        def years_ago(years):
            try:
                return today.replace(year=today.year - years)
            except ValueError:  # 闰日映射到非闰年的二月末
                return today.replace(year=today.year - years, day=28)

        # 定义年龄区间
        age_ranges = [
            {'name': '18岁以下', 'min': 0, 'max': 18},
            {'name': '18-25岁', 'min': 18, 'max': 26},
            {'name': '26-35岁', 'min': 26, 'max': 36},
            {'name': '36-50岁', 'min': 36, 'max': 51},
            {'name': '50岁以上', 'min': 51, 'max': 200}
        ]
        
        from core.models import SystemLog as Activity

        start, end = sales_period(request.query_params)
        passengers = reporting.within(Passenger.objects.all(), 'created_at', start, end)
        totals = passengers.aggregate(**{
            f'age_{i}': Count('pk', filter=Q(birth_date__gt=years_ago(item['max']),
                                             birth_date__lte=years_ago(item['min'])))
            for i, item in enumerate(age_ranges)
        })
        age_distribution = [{'age_range': item['name'], 'count': totals[f'age_{i}']}
                            for i, item in enumerate(age_ranges)]
        until = localdate(end) if end else today
        first_month = (localdate(start) if start else until - datetime.timedelta(days=365)).replace(day=1)
        if (until - first_month).days > 3660:
            raise serializers.ValidationError({'detail': '用户增长查询的日期跨度请控制在十年内'})
        start = start or make_aware(datetime.datetime.combine(first_month, datetime.time.min))

        def monthly_counts(qs, field, target):
            groups = (reporting.within(qs, field, start, end).annotate(month=TruncMonth(field))
                      .values('month').annotate(total=Count(target, distinct=True)).order_by())
            return {row['month'].date(): row['total'] for row in groups}

        new_users = monthly_counts(User.objects.all(), 'date_joined', 'pk')
        active_users = monthly_counts(Activity.objects.all(), 'created_at', 'user_id')
        user_growth = []
        month = first_month
        while month <= until:
            user_growth.append({
                'month': month.strftime('%Y-%m'),
                'new_users': new_users.get(month, 0),
                'active_users': active_users.get(month, 0),
            })
            if month.year == 9999 and month.month == 12:
                break
            month = (month + datetime.timedelta(days=32)).replace(day=1)

        return Response({
            'age_distribution': age_distribution,
            'user_growth': user_growth
        })

class FlightVisualization(APIView):
    """航班可视化分析接口
    
    提供航班上座率和航线地图数据，所有数据均来自真实数据库查询。
    
    返回数据:
    - flight_load: 各航线的平均上座率
    - route_map: 航线地图数据（城市坐标和航线信息）
    """
    permission_classes = [permissions.IsAuthenticated]
    
    # 城市坐标数据（用于航线地图展示）
    CITY_COORDINATES = {
        '北京': [116.405285, 39.904989],
        '上海': [121.472644, 31.231706],
        '广州': [113.280637, 23.125178],
        '深圳': [114.085947, 22.547],
        '成都': [104.065735, 30.659462],
        '西安': [108.948024, 34.263161],
        '杭州': [120.153576, 30.287459],
        '重庆': [106.504962, 29.533155],
        '南京': [118.767413, 32.041544],
        '武汉': [114.298572, 30.584355],
        '天津': [117.190182, 39.125596],
        '青岛': [120.355173, 36.082982],
        '大连': [121.618622, 38.914590],
        '厦门': [118.089425, 24.479834],
        '昆明': [102.712251, 25.040609],
        '长沙': [112.982279, 28.19409],
        '郑州': [113.665412, 34.757975],
        '沈阳': [123.429096, 41.796767],
        '哈尔滨': [126.642464, 45.756967],
        '三亚': [109.508268, 18.247872],
        '海口': [110.33119, 20.031971],
        '贵阳': [106.713478, 26.578343],
        '南宁': [108.320004, 22.82402],
        '福州': [119.306239, 26.075302],
        '合肥': [117.283042, 31.86119],
        '济南': [117.000923, 36.675807],
        '石家庄': [114.502461, 38.045474],
        '太原': [112.549248, 37.857014],
        '兰州': [103.823557, 36.058039],
        '乌鲁木齐': [87.617733, 43.792818],
        '拉萨': [91.132212, 29.660361],
        '银川': [106.278179, 38.46637],
        '西宁': [101.778916, 36.623178],
        '呼和浩特': [111.670801, 40.818311],
        '长春': [125.3245, 43.886841],
        '南昌': [115.892151, 28.676493],
        '珠海': [113.553986, 22.224979],
        '无锡': [120.301663, 31.574729],
        '宁波': [121.549792, 29.868388],
        '温州': [120.672111, 28.000575],
        '烟台': [121.391382, 37.539297],
    }
    
    @classmethod
    def coordinates(cls):
        from core.models import City

        coords = dict(cls.CITY_COORDINATES)
        cities = City.objects.filter(longitude__isnull=False, latitude__isnull=False)
        coords.update({city.name: [float(city.longitude), float(city.latitude)] for city in cities})
        return coords

    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        flights = reporting.within(Flight.objects.all(), 'departure_time', *sales_period(request.query_params))
        all_routes = list(reporting.route_occupancy(flights))
        flight_load = [{
            'name': f"{route['departure_city']}-{route['arrival_city']}",
            'value': reporting.percent(route['occupied'], route['capacity_sum'])
        } for route in all_routes[:10]]

        # 收集所有涉及的城市
        cities_in_routes = set()
        for route in all_routes:
            cities_in_routes.add(route['departure_city'])
            cities_in_routes.add(route['arrival_city'])
        
        # 构建城市坐标数据（只包含有航线的城市）
        coords = self.coordinates()
        city_coordinates = {city: coords[city] for city in cities_in_routes if city in coords}
        
        # 构建航线数据
        route_lines = []
        for route in all_routes:
            dep = route['departure_city']
            arr = route['arrival_city']
            
            # 检查两个城市是否都有坐标
            if dep in city_coordinates and arr in city_coordinates:
                route_lines.append({
                    'from': dep,
                    'to': arr,
                    'coords': [city_coordinates[dep], city_coordinates[arr]],
                    'value': route['count']
                })
        
        return Response({
            'flight_load': flight_load,
            'route_map': {
                'cities': city_coordinates,
                'routes': route_lines
            }
        })

class RouteAnalytics(APIView):
    """按有效机票票面收入统计前十条航线。仅使用用户显式提供的成本率做测算。"""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if not is_app_admin(request.user):
            return Response({'detail': '权限不足'}, status=403)

        params = request.query_params
        metric = params.get('metric', 'revenue')
        if metric not in ('revenue', 'profit', 'roi'):
            return Response({'detail': '不支持的航线指标'}, status=400)
        rate = None
        if params.get('cost_percent'):
            rate = serializers.DecimalField(
                max_digits=7, decimal_places=2, min_value=Decimal('0.01')
            ).run_validation(params['cost_percent'])
        if metric != 'revenue' and rate is None:
            return Response({'detail': '测算利润或 ROI 需要提供成本率'}, status=400)

        departure, arrival = 'tickets__flight__departure_city', 'tickets__flight__arrival_city'
        routes = ticket_sales(*sales_period(params)).values(departure, arrival).annotate(
            flights=Count('tickets__flight', distinct=True), revenue=Sum('tickets__price')
        ).order_by('-revenue', departure, arrival)[:10]

        def rounded(n):
            return n.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        rows = []
        for route in routes:
            revenue = rounded(route['revenue'])
            row = {
                'route': f"{route[departure]}-{route[arrival]}",
                'flights': route['flights'], 'revenue': float(revenue),
                'profit': None, 'roi': None
            }
            if rate is not None:
                cost = rounded(revenue * rate / 100)
                profit = revenue - cost
                row['profit'] = float(profit)
                if cost:
                    row['roi'] = float(rounded(profit * 100 / cost))
            row['value'] = row[metric]
            rows.append(row)
        return Response({'metric': metric, 'cost_percent': rate, 'route_data': rows})


class SalesAnalytics(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(reporting.sales_with_growth(request.query_params))


class CustomerSegments(APIView):
    """客户分群分析接口
    
    基于用户消费总额将用户分为高/中/低价值三个群体：
    - 高价值: 消费总额 >= 3000 元
    - 中价值: 1000 元 <= 消费总额 < 3000 元
    - 低价值: 消费总额 < 1000 元
    """
    permission_classes = [permissions.IsAuthenticated]
    
    # 分群阈值常量
    HIGH_VALUE_THRESHOLD = 3000
    MEDIUM_VALUE_THRESHOLD = 1000
    
    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        # 基于 Order.total_price 聚合计算每个用户的消费总额
        user_spending = Order.objects.filter(
            status='paid'
        ).values('user').annotate(
            total_spend=Sum('total_price')
        )
        
        # 初始化分群数据
        high_value = {'count': 0, 'total_spend': 0.0, 'users': []}
        medium_value = {'count': 0, 'total_spend': 0.0, 'users': []}
        low_value = {'count': 0, 'total_spend': 0.0, 'users': []}
        
        # 按消费金额分群
        for user_data in user_spending:
            spend = float(user_data['total_spend']) if user_data['total_spend'] else 0
            
            if spend >= self.HIGH_VALUE_THRESHOLD:
                high_value['count'] += 1
                high_value['total_spend'] += spend
            elif spend >= self.MEDIUM_VALUE_THRESHOLD:
                medium_value['count'] += 1
                medium_value['total_spend'] += spend
            else:
                low_value['count'] += 1
                low_value['total_spend'] += spend
        
        # 计算总用户数
        total_users = high_value['count'] + medium_value['count'] + low_value['count']
        
        # 构建返回数据
        segments = []
        
        # 高价值客户
        if high_value['count'] > 0:
            segments.append({
                'name': '高价值客户',
                'count': high_value['count'],
                'avg_spend': round(high_value['total_spend'] / high_value['count'], 2),
                'total_spend': round(high_value['total_spend'], 2),
                'percentage': round(high_value['count'] / total_users * 100, 1) if total_users > 0 else 0
            })
        else:
            segments.append({
                'name': '高价值客户',
                'count': 0,
                'avg_spend': 0,
                'total_spend': 0,
                'percentage': 0
            })
        
        # 中价值客户
        if medium_value['count'] > 0:
            segments.append({
                'name': '中价值客户',
                'count': medium_value['count'],
                'avg_spend': round(medium_value['total_spend'] / medium_value['count'], 2),
                'total_spend': round(medium_value['total_spend'], 2),
                'percentage': round(medium_value['count'] / total_users * 100, 1) if total_users > 0 else 0
            })
        else:
            segments.append({
                'name': '中价值客户',
                'count': 0,
                'avg_spend': 0,
                'total_spend': 0,
                'percentage': 0
            })
        
        # 低价值客户
        if low_value['count'] > 0:
            segments.append({
                'name': '低价值客户',
                'count': low_value['count'],
                'avg_spend': round(low_value['total_spend'] / low_value['count'], 2),
                'total_spend': round(low_value['total_spend'], 2),
                'percentage': round(low_value['count'] / total_users * 100, 1) if total_users > 0 else 0
            })
        else:
            segments.append({
                'name': '低价值客户',
                'count': 0,
                'avg_spend': 0,
                'total_spend': 0,
                'percentage': 0
            })
        
        return Response({
            'segments': segments,
            'total_users': total_users
        })

class CustomerLoyalty(APIView):
    """客户忠诚度分析接口
    
    分析客户的忠诚度指数、乘机频率和消费水平，用于散点图展示。
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        # 获取时间范围参数
        start_date = request.query_params.get('start_date')
        end_date = request.query_params.get('end_date')
        
        # 基础查询
        orders = Order.objects.filter(status='paid')
        if start_date:
            orders = orders.filter(created_at__date__gte=start_date)
        if end_date:
            orders = orders.filter(created_at__date__lte=end_date)
        
        # 计算每个用户的订单数和消费总额
        user_stats = orders.values('user').annotate(
            order_count=Count('id'),
            total_spend=Sum('total_price')
        )
        
        # 计算最大订单数用于归一化忠诚度指数
        max_orders = max([u['order_count'] for u in user_stats], default=1)
        
        # 构建忠诚度数据点
        loyalty_levels = []
        for user_data in user_stats:
            order_count = user_data['order_count']
            total_spend = float(user_data['total_spend']) if user_data['total_spend'] else 0
            avg_spend = total_spend / order_count if order_count > 0 else 0
            
            # 忠诚度指数 = 订单数 / 最大订单数 (0-1)
            loyalty_index = round(order_count / max_orders, 2) if max_orders > 0 else 0
            
            loyalty_levels.append({
                'name': f'用户{user_data["user"]}',
                'value': [loyalty_index, order_count, round(avg_spend, 2)]
            })
        
        # 计算留存趋势（按月统计回购用户比例）
        retention_trend = self._calculate_retention_trend(orders)
        
        # 按忠诚度分组的消费统计
        loyalty_spending = self._calculate_loyalty_spending(user_stats)
        
        return Response({
            'loyalty_levels': loyalty_levels,
            'retention_trend': retention_trend,
            'loyalty_spending': loyalty_spending
        })
    
    def _calculate_retention_trend(self, orders):
        """计算留存趋势"""
        from django.db.models.functions import TruncMonth
        
        # 按月统计有订单的用户数
        monthly_users = orders.annotate(
            month=TruncMonth('created_at')
        ).values('month').annotate(
            user_count=Count('user', distinct=True)
        ).order_by('month')
        
        months = []
        rates = []
        prev_users = set()
        
        for month_data in monthly_users:
            month_str = month_data['month'].strftime('%Y-%m') if month_data['month'] else ''
            months.append(month_str)
            
            # 获取当月用户
            current_month_users = set(orders.filter(
                created_at__year=month_data['month'].year,
                created_at__month=month_data['month'].month
            ).values_list('user', flat=True))
            
            # 计算回购率（当月用户中有多少是之前的用户）
            if prev_users:
                returning = len(current_month_users & prev_users)
                rate = round(returning / len(current_month_users) * 100, 1) if current_month_users else 0
            else:
                rate = 0
            
            rates.append(rate)
            prev_users = prev_users | current_month_users
        
        return {
            'months': months,
            'rates': rates
        }
    
    def _calculate_loyalty_spending(self, user_stats):
        """按忠诚度分组计算消费统计"""
        # 分组：低频(1-2次)、中频(3-5次)、高频(6次以上)
        low_freq = {'count': 0, 'total_spend': 0.0}
        mid_freq = {'count': 0, 'total_spend': 0.0}
        high_freq = {'count': 0, 'total_spend': 0.0}
        
        for user_data in user_stats:
            order_count = user_data['order_count']
            spend = float(user_data['total_spend']) if user_data['total_spend'] else 0.0
            
            if order_count <= 2:
                low_freq['count'] += 1
                low_freq['total_spend'] += spend
            elif order_count <= 5:
                mid_freq['count'] += 1
                mid_freq['total_spend'] += spend
            else:
                high_freq['count'] += 1
                high_freq['total_spend'] += spend
        
        return [
            {
                'name': '低频用户(1-2次)',
                'user_count': low_freq['count'],
                'avg_spend': round(low_freq['total_spend'] / low_freq['count'], 2) if low_freq['count'] > 0 else 0
            },
            {
                'name': '中频用户(3-5次)',
                'user_count': mid_freq['count'],
                'avg_spend': round(mid_freq['total_spend'] / mid_freq['count'], 2) if mid_freq['count'] > 0 else 0
            },
            {
                'name': '高频用户(6次+)',
                'user_count': high_freq['count'],
                'avg_spend': round(high_freq['total_spend'] / high_freq['count'], 2) if high_freq['count'] > 0 else 0
            }
        ]

class RouteMap(APIView):
    """航线地图分析接口"""
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        flights = reporting.within(Flight.objects.exclude(status='canceled'), 'departure_time',
                                   *sales_period(request.query_params))
        sales = (reporting.sold_tickets().filter(flight_id__in=flights.values('pk'))
                 .values('flight__departure_city', 'flight__arrival_city').annotate(amount=Sum('price')))
        amounts = {(r['flight__departure_city'], r['flight__arrival_city']): r['amount'] for r in sales}
        coords = FlightVisualization.coordinates()
        traffic = {}
        lines = []
        for route in reporting.route_occupancy(flights):
            dep, arr = route['departure_city'], route['arrival_city']
            for city in (dep, arr):
                traffic[city] = traffic.get(city, 0) + route['count']
            if dep in coords and arr in coords:
                lines.append({
                    'route': f'{dep}-{arr}', 'from': dep, 'to': arr, 'coords': [coords[dep], coords[arr]],
                    'count': route['count'], 'revenue': reporting.money(amounts.get((dep, arr)))
                })
        return Response({
            'routes': lines,
            'cities': [{'name': city, 'coords': coords[city], 'traffic': count, 'value': count}
                       for city, count in traffic.items() if city in coords]
        })


class PivotData(APIView):
    """数据透视表接口
    
    支持的维度:
    - city: 按城市聚合航班和收入数据
    - paymentMethod: 按支付方式聚合订单数据
    
    支持的指标:
    - revenue: 销售额
    - orders: 订单数
    - averageValue: 平均客单价
    - refundRate: 退票率
    """
    permission_classes = [permissions.IsAuthenticated]
    
    # 支持的维度列表
    SUPPORTED_DIMENSIONS = ['city', 'paymentMethod']
    
    def get(self, request):
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        # 获取维度和指标参数
        dimension = request.query_params.get('dimension', 'city')
        metric = request.query_params.get('metric', 'revenue')
        
        # 验证维度参数
        if dimension not in self.SUPPORTED_DIMENSIONS:
            return Response({
                'detail': f'不支持的维度: {dimension}',
                'supported_dimensions': self.SUPPORTED_DIMENSIONS
            }, status=400)
        
        pivot_data = []
        
        if dimension == 'city':
            pivot_data = self._aggregate_by_city(metric)
        elif dimension == 'paymentMethod':
            pivot_data = self._aggregate_by_payment_method(metric)

        # 排序
        pivot_data.sort(key=lambda x: x['value'], reverse=True)
        
        # 指标名称映射
        metric_labels = {
            'revenue': '销售额',
            'orders': '订单数',
            'averageValue': '平均客单价',
            'refundRate': '退票率'
        }
        
        return Response({
            'dimension': dimension,
            'metric': metric,
            'metric_label': metric_labels.get(metric, metric),
            'data': pivot_data
        })
    
    def _calculate_refund_rate(self, tickets_queryset):
        """计算退票率"""
        total_tickets = tickets_queryset.count()
        if total_tickets == 0:
            return 0
        refunded_tickets = tickets_queryset.filter(status='refunded').count()
        return round(refunded_tickets / total_tickets * 100, 2)
    
    def _aggregate_by_city(self, metric):
        """按城市维度聚合数据"""
        # 获取所有城市（出发城市和到达城市）
        cities = set()
        
        departure_cities = Flight.objects.values_list('departure_city', flat=True).distinct()
        arrival_cities = Flight.objects.values_list('arrival_city', flat=True).distinct()
        
        cities.update(departure_cities)
        cities.update(arrival_cities)
        
        pivot_data = []
        total_value = 0
        
        for city in cities:
            # 获取该城市相关的航班（出发或到达）
            city_flights = Flight.objects.filter(
                departure_city=city
            ) | Flight.objects.filter(
                arrival_city=city
            )
            flight_ids = city_flights.values_list('id', flat=True)
            
            # 获取该城市相关的机票
            city_tickets = Ticket.objects.filter(flight_id__in=flight_ids)
            
            if metric == 'revenue':
                # 销售额：该城市相关机票的总收入
                value = city_tickets.aggregate(total=Sum('price'))['total'] or 0
                value = float(value)
            elif metric == 'orders':
                # 订单数：该城市相关机票的订单数
                value = city_tickets.values('order_id').distinct().count()
            elif metric == 'averageValue':
                # 平均客单价：该城市相关订单的平均金额
                order_ids = city_tickets.values_list('order_id', flat=True).distinct()
                avg_result = Order.objects.filter(id__in=order_ids, status='paid').aggregate(
                    avg=Avg('total_price')
                )
                value = float(avg_result['avg']) if avg_result['avg'] else 0
            elif metric == 'refundRate':
                # 退票率：该城市相关机票的退票率
                value = self._calculate_refund_rate(city_tickets)
            else:
                value = 0
            
            total_value += value
            
            pivot_data.append({
                'dimension': city,
                'value': round(value, 2) if metric in ['revenue', 'averageValue'] else value,
                'flight_count': city_flights.count()
            })
        
        # 计算百分比
        for item in pivot_data:
            if total_value > 0:
                item['percentage'] = round(item['value'] / total_value * 100, 2)
            else:
                item['percentage'] = 0
        
        return pivot_data
    
    def _aggregate_by_payment_method(self, metric):
        """按支付方式维度聚合数据"""
        # 获取所有支付方式
        payment_methods = Order.objects.filter(
            status='paid',
            payment_method__isnull=False
        ).exclude(
            payment_method=''
        ).values_list('payment_method', flat=True).distinct()
        
        pivot_data = []
        total_value = 0
        
        for payment_method in payment_methods:
            # 获取该支付方式的订单
            method_orders = Order.objects.filter(
                status='paid',
                payment_method=payment_method
            )
            
            if metric == 'revenue':
                # 销售额：该支付方式的总收入
                value = method_orders.aggregate(total=Sum('total_price'))['total'] or 0
                value = float(value)
            elif metric == 'orders':
                # 订单数：该支付方式的订单数量
                value = method_orders.count()
            elif metric == 'averageValue':
                # 平均客单价：该支付方式的平均订单金额
                avg_result = method_orders.aggregate(avg=Avg('total_price'))
                value = float(avg_result['avg']) if avg_result['avg'] else 0
            elif metric == 'refundRate':
                # 退票率：该支付方式订单的退票率
                order_ids = method_orders.values_list('id', flat=True)
                method_tickets = Ticket.objects.filter(order_id__in=order_ids)
                value = self._calculate_refund_rate(method_tickets)
            else:
                value = 0
            
            total_value += value
            
            pivot_data.append({
                'dimension': payment_method,
                'value': round(value, 2) if metric in ['revenue', 'averageValue'] else value,
                'order_count': method_orders.count()
            })
        
        # 计算百分比
        for item in pivot_data:
            if total_value > 0:
                item['percentage'] = round(item['value'] / total_value * 100, 2)
            else:
                item['percentage'] = 0
        
        return pivot_data
    

class RealtimeData(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(reporting.realtime())


class MultiDimensionAnalysisView(APIView):
    """
    
    POST /api/analytics/business-intelligence/multi-dimension/
    
    支持按时间、航线、舱位、用户分群等维度进行数据分析，
    计算收入、订单数、平均票价等关键指标。
    
    请求参数:
    - dimensions: 分析维度列表 ['time', 'route', 'cabin_class', 'user_segment']
    - metrics: 指标列表 ['revenue', 'order_count', 'avg_price', 'ticket_count']
    - start_date: 开始日期 (YYYY-MM-DD 或 ISO 格式)
    - end_date: 结束日期 (YYYY-MM-DD 或 ISO 格式)
    - time_granularity: 时间粒度 (day, week, month, quarter, year)
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """POST /api/analytics/business-intelligence/multi-dimension/"""
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        from .services import MultiDimensionAnalytics
        
        # 解析请求参数
        dimensions = request.data.get('dimensions', ['time'])
        metrics = request.data.get('metrics', ['revenue', 'order_count'])
        start_date, end_date = sales_period(request.data)
        time_granularity = request.data.get('time_granularity', 'month')
        
        if not isinstance(dimensions, list) or not dimensions or not isinstance(metrics, list) or not metrics:
            return Response({'detail': '请指定分析维度和指标列表'}, status=400)
        if time_granularity not in ('day', 'week', 'month', 'quarter', 'year'):
            return Response({'detail': '不支持的时间粒度'}, status=400)
        valid_dimensions = ['time', 'route', 'cabin_class', 'user_segment']
        for dim in dimensions:
            if dim not in valid_dimensions:
                return Response({
                    'detail': f'不支持的维度: {dim}',
                    'valid_dimensions': valid_dimensions
                }, status=400)
        
        # 验证指标参数
        valid_metrics = ['revenue', 'order_count', 'avg_price', 'ticket_count']
        for metric in metrics:
            if metric not in valid_metrics:
                return Response({
                    'detail': f'不支持的指标: {metric}',
                    'valid_metrics': valid_metrics
                }, status=400)
        
        # 执行多维度分析
        analytics = MultiDimensionAnalytics()
        result = analytics.analyze(
            dimensions=dimensions,
            metrics=metrics,
            start_date=start_date,
            end_date=end_date,
            time_granularity=time_granularity,
        )
        
        return Response(result)
    

class PivotDataView(APIView):
    """
    
    POST /api/analytics/pivot-data/
    
    支持动态配置行维度、列维度和聚合方式，生成透视表数据。
    
    请求参数:
    - row_dimensions: 行维度列表 ['departure_city', 'arrival_city', 'cabin_class', 'payment_method']
    - col_dimensions: 列维度列表
    - value_metric: 值指标 (total_price, revenue, ticket_price, ticket_count)
    - aggregation: 聚合方式 (sum, count, avg)
    - start_date: 开始日期
    - end_date: 结束日期
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """POST /api/analytics/pivot-data/"""
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        from .services import PivotTableEngine
        
        # 解析请求参数
        row_dimensions = request.data.get('row_dimensions', [])
        col_dimensions = request.data.get('col_dimensions', [])
        value_metric = request.data.get('value_metric', 'total_price')
        aggregation = request.data.get('aggregation', 'sum')
        start_date = self._parse_date(request.data.get('start_date'))
        end_date = self._parse_date(request.data.get('end_date'))
        
        # 验证聚合方式
        valid_aggregations = ['sum', 'count', 'avg']
        if aggregation not in valid_aggregations:
            return Response({
                'detail': f'不支持的聚合方式: {aggregation}',
                'valid_aggregations': valid_aggregations
            }, status=400)
        
        # 生成透视表数据
        engine = PivotTableEngine()
        result = engine.generate(
            row_dimensions=row_dimensions,
            col_dimensions=col_dimensions,
            value_metric=value_metric,
            aggregation=aggregation,
            start_date=start_date,
            end_date=end_date,
        )
        
        return Response(result)
    
    def _parse_date(self, date_str):
        """解析日期字符串为 datetime 对象"""
        if not date_str:
            return None
        
        try:
            if 'T' in str(date_str):
                return datetime.datetime.fromisoformat(str(date_str).replace('Z', '+00:00'))
            return datetime.datetime.strptime(str(date_str), '%Y-%m-%d')
        except (ValueError, TypeError):
            return None


class PivotExportView(APIView):
    """
    
    POST /api/analytics/pivot-data/export/
    
    将透视表数据导出为 CSV 格式。
    
    请求参数与 PivotDataView 相同。
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def post(self, request):
        """POST /api/analytics/pivot-data/export/"""
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        from django.http import HttpResponse
        from .services import PivotTableEngine
        
        # 解析请求参数
        row_dimensions = request.data.get('row_dimensions', [])
        col_dimensions = request.data.get('col_dimensions', [])
        value_metric = request.data.get('value_metric', 'total_price')
        aggregation = request.data.get('aggregation', 'sum')
        start_date = self._parse_date(request.data.get('start_date'))
        end_date = self._parse_date(request.data.get('end_date'))
        
        # 生成透视表数据
        engine = PivotTableEngine()
        pivot_result = engine.generate(
            row_dimensions=row_dimensions,
            col_dimensions=col_dimensions,
            value_metric=value_metric,
            aggregation=aggregation,
            start_date=start_date,
            end_date=end_date,
        )
        
        # 导出为 CSV
        csv_content = engine.export_csv(pivot_result['data'])
        
        # 返回 CSV 文件响应
        response = HttpResponse(csv_content, content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="pivot_data.csv"'
        return response
    
    def _parse_date(self, date_str):
        """解析日期字符串为 datetime 对象"""
        if not date_str:
            return None
        
        try:
            if 'T' in str(date_str):
                return datetime.datetime.fromisoformat(str(date_str).replace('Z', '+00:00'))
            return datetime.datetime.strptime(str(date_str), '%Y-%m-%d')
        except (ValueError, TypeError):
            return None



class TrendsView(APIView):
    """
    
    GET /api/analytics/business-intelligence/trends/
    
    提供移动平均计算、同比分析、异常检测和季节性模式识别功能。
    
    查询参数:
    - start_date: 开始日期 (YYYY-MM-DD)
    - end_date: 结束日期 (YYYY-MM-DD)
    - metric: 分析指标 (revenue, order_count)，默认 revenue
    - window_size: 移动平均窗口大小，默认 7
    - anomaly_threshold: 异常检测阈值（Z-score），默认 2.0
    """
    permission_classes = [permissions.IsAuthenticated]
    
    def get(self, request):
        """GET /api/analytics/business-intelligence/trends/"""
        user = request.user
        if not is_app_admin(user):
            return Response({'detail': '权限不足'}, status=403)
        
        start_date, end_date = sales_period(request.query_params)
        try:
            from .services import MultiDimensionAnalytics, TrendAnalyzer

            metric = request.query_params.get('metric', 'revenue')
            
            try:
                window_size = int(request.query_params.get('window_size', 7))
                if window_size < 1:
                    window_size = 7
            except (ValueError, TypeError):
                window_size = 7
            
            try:
                anomaly_threshold = float(request.query_params.get('anomaly_threshold', 2.0))
                if anomaly_threshold <= 0:
                    anomaly_threshold = 2.0
            except (ValueError, TypeError):
                anomaly_threshold = 2.0
            
            # 验证指标参数
            valid_metrics = ['revenue', 'order_count']
            if metric not in valid_metrics:
                return Response({
                    'detail': f'不支持的指标: {metric}',
                    'valid_metrics': valid_metrics
                }, status=400)
            
            # 获取基础时间序列数据
            analytics = MultiDimensionAnalytics()
            base_data = analytics.analyze(
                dimensions=['time'],
                metrics=['revenue', 'order_count'],
                start_date=start_date,
                end_date=end_date,
                time_granularity='day',
            )
            
            data = base_data.get('data', [])
            
            # 为数据添加 period 字段（用于季节性分析）
            for item in data:
                if 'time_period' in item:
                    item['period'] = item['time_period']
            
            # 初始化趋势分析器
            analyzer = TrendAnalyzer()
            
            with_ma = analyzer.calculate_moving_average(data, metric, window_size)
            
            with_anomalies = analyzer.detect_anomalies(with_ma, metric, anomaly_threshold)
            
            seasonal = analyzer.identify_seasonal_patterns(data, metric)
            
            # 获取去年同期数据
            yoy_data = []
            if start_date and end_date:
                def previous_year(value):
                    try:
                        return value.replace(year=value.year - 1)
                    except ValueError:  # 闰年 2 月 29 日
                        return value.replace(year=value.year - 1, day=28)

                prev_start = previous_year(start_date)
                prev_end = previous_year(end_date)
                prev_data = analytics.analyze(
                    dimensions=['time'],
                    metrics=['revenue', 'order_count'],
                    start_date=prev_start,
                    end_date=prev_end,
                    time_granularity='day',
                )
                
                # 时间序列的键包含年份。按日历日期配对，避免去年收入始终匹配为零。
                prior = {item['time_period'][:10]: item[metric] for item in prev_data['data']}
                aligned = []
                for item in data:
                    date = datetime.date.fromisoformat(item['period'][:10])
                    key = previous_year(date).isoformat()
                    aligned.append({'period': item['period'], metric: prior.get(key, 0)})
                yoy_data = analyzer.year_over_year(data, aligned, metric)

            anomaly_count = sum(1 for item in with_anomalies if item.get('is_anomaly', False))
            total_count = len(with_anomalies)
            
            if total_count == 0:
                confidence = 'low'
            elif anomaly_count / total_count > 0.2:
                confidence = 'low'
            elif anomaly_count / total_count > 0.1:
                confidence = 'medium'
            else:
                confidence = 'high'
            
            return Response({
                'trend_data': with_anomalies,
                'seasonal_patterns': seasonal,
                'year_over_year': yoy_data,
                'confidence': confidence,
                'parameters': {
                    'metric': metric,
                    'window_size': window_size,
                    'anomaly_threshold': anomaly_threshold,
                },
                'summary': {
                    'total_records': total_count,
                    'anomaly_count': anomaly_count,
                    'peak_month': seasonal.get('peak_month'),
                    'low_month': seasonal.get('low_month'),
                }
            })
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"趋势分析失败: {str(e)}", exc_info=True)
            return Response({
                'trend_data': [],
                'seasonal_patterns': {},
                'year_over_year': [],
                'confidence': 'low',
                'error': '趋势计算失败，请稍后再试',
                'summary': {
                    'total_records': 0,
                    'anomaly_count': 0,
                    'peak_month': None,
                    'low_month': None,
                }
            })
    

class RouteRecommendationView(APIView):
    """

    为用户提供个性化航线推荐：
    - 已登录用户：基于协同过滤算法的个性化推荐
    - 未登录用户或冷启动用户：热门航线推荐

    Query Params:
        limit: int (default=5) - 返回推荐数量

    Response:
        {
            'recommendation_type': 'collaborative' | 'popular',
            'recommendations': [...],
            'total': int
        }
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        """
        GET /api/analytics/recommendations/routes/

        返回当前用户的航线推荐。
        """
        from .services import CollaborativeFilteringEngine, PopularRouteService, available_route_options

        try:
            limit = int(request.query_params.get('limit', 5))
            limit = min(limit, 30) if limit > 0 else 5
        except (ValueError, TypeError):
            limit = 5

        available = available_route_options()
        recommendations = []
        kind = 'popular'
        if available and request.user.is_authenticated:
            matches = CollaborativeFilteringEngine().generate_recommendations(
                user_id=request.user.pk, limit=limit, valid_routes=set(available)
            )
            recommendations = [{**available[row['route']], **row} for row in matches]
            if recommendations:
                kind = 'collaborative'

        if not recommendations:
            recommendations = PopularRouteService().get_popular_routes(limit, available)
        return Response({
            'recommendation_type': kind,
            'recommendations': recommendations,
            'total': len(recommendations)
        })
