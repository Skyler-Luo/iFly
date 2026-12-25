"""控制台及分析页面使用的统计口径。所有日期按 Django 本地时区分组。"""
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Count, Exists, F, OuterRef, Q, Sum
from django.db.models.functions import TruncDay, TruncMinute, TruncMonth, TruncWeek
from django.utils import timezone
from rest_framework import serializers

from accounts.models import User
from booking.models import Order, Ticket
from core.models import SystemLog
from flight.models import Flight

INTERVALS = {'day': TruncDay, 'week': TruncWeek, 'month': TruncMonth}


def money(value):
    return float(Decimal(value or 0).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def percent(value, total):
    return round(float(value) * 100 / float(total), 2) if total else None


def growth(current, previous):
    return percent(current - previous, previous) if previous else None


def within(queryset, field, start, end):
    if start:
        queryset = queryset.filter(**{field + '__gte': start})
    if end:
        queryset = queryset.filter(**{field + '__lte': end})
    return queryset


def sales_period(params):
    """仅输入日期时包含结束日全天。提供 ISO 时间时保留具体时刻。"""
    def parse(field, end=False):
        raw = params.get(field)
        if not raw:
            return None
        if isinstance(raw, str) and len(raw) == 10:
            day = serializers.DateField().run_validation(raw)
            return timezone.make_aware(datetime.combine(day, time.max if end else time.min))
        return serializers.DateTimeField().run_validation(raw)

    start, end = parse('start_date'), parse('end_date', True)
    if start and end and start > end:
        raise serializers.ValidationError({'detail': '开始日期不能晚于结束日期'})
    return start, end


def sold_tickets(start=None, end=None):
    """票面收入按下单时间归属。已退票和改签旧票不再计入。"""
    tickets = Ticket.objects.filter(order__status__in=['paid', 'completed'], status__in=['valid', 'used'])
    return within(tickets, 'order__created_at', start, end)


def route_filter(queryset, params, prefix=''):
    for field in ('departure_city', 'arrival_city'):
        if params.get(field):
            queryset = queryset.filter(**{prefix + field: params[field]})
    return queryset


def time_unit(params):
    return serializers.ChoiceField(choices=list(INTERVALS)).run_validation(params.get('time_unit', 'day'))


def ticket_totals():
    return {'revenue': Sum('price'), 'ticket_count': Count('pk'), 'order_count': Count('order_id', distinct=True)}


def ticket_summary(row):
    amount = row['revenue'] or 0
    return {
        'revenue': money(amount), 'ticket_count': row['ticket_count'], 'order_count': row['order_count'],
        'avg_price': money(amount / row['ticket_count']) if row['ticket_count'] else None
    }


def cabin_sales(tickets):
    groups = tickets.values('cabin_class').annotate(**ticket_totals()).order_by('-revenue', 'cabin_class')
    return [{'cabin_class': r['cabin_class'], **ticket_summary(r)} for r in groups]


def revenue_trend(tickets, unit):
    groups = (tickets.annotate(bucket=INTERVALS[unit]('order__created_at')).values('bucket')
              .annotate(**ticket_totals()).order_by('bucket'))
    return [{'date': r['bucket'].date().isoformat(), **ticket_summary(r), 'count': r['order_count'],
             'avg_order_value': money(r['revenue'] / r['order_count'])} for r in groups]


def sales_with_growth(params):
    """按相同日历日期取上年收入，周、月汇总使用同一筛选区间内的对照日期。"""
    start, end = sales_period(params)
    unit = time_unit(params)
    rows = revenue_trend(sold_tickets(start, end), unit)
    if rows:
        def prior(stamp):
            if not stamp or stamp.year == 1:
                return None
            try:
                return stamp.replace(year=stamp.year - 1)
            except ValueError:
                return stamp.replace(year=stamp.year - 1, day=28)

        previous = (sold_tickets(prior(start), prior(end)).annotate(day=TruncDay('order__created_at'))
                    .values('day').annotate(amount=Sum('price')).order_by())
        totals = defaultdict(Decimal)
        for item in previous:
            try:
                day = item['day'].date().replace(year=item['day'].year + 1)
            except ValueError:  # 去年 2 月 29 日在本年无对应日期。
                continue
            if (start and day < start.date()) or (end and day > end.date()):
                continue
            if unit == 'week':
                day -= timedelta(days=day.weekday())
            elif unit == 'month':
                day = day.replace(day=1)
            totals[day.isoformat()] += item['amount']
        for row in rows:
            prior_amount = totals.get(row['date'])
            row['previous_revenue'] = money(prior_amount) if prior_amount is not None else None
            row['growth_rate'] = growth(row['revenue'], row['previous_revenue'])
    return {'sales_trend': rows, 'time_unit': unit}


def revenue_report(params):
    start, end = sales_period(params)
    unit = time_unit(params)
    tickets = sold_tickets(start, end)
    routes = list(tickets.values('flight__departure_city', 'flight__arrival_city')
                  .distinct().order_by('flight__departure_city', 'flight__arrival_city'))
    tickets = route_filter(tickets, params, 'flight__')
    if params.get('cabin_class'):
        cabin = serializers.ChoiceField(choices=Ticket.CABIN_CLASS_CHOICES).run_validation(params['cabin_class'])
        tickets = tickets.filter(cabin_class=cabin)
    summary = ticket_summary(tickets.aggregate(**ticket_totals()))
    comparison = {}
    if start and end and (end.date() - start.date()).days < start.date().toordinal() - 1:
        days = (end.date() - start.date()).days + 1
        earlier = route_filter(sold_tickets(start - timedelta(days=days), end - timedelta(days=days)), params, 'flight__')
        if params.get('cabin_class'):
            earlier = earlier.filter(cabin_class=params['cabin_class'])
        previous = earlier.values('flight__departure_city', 'flight__arrival_city').annotate(total=Sum('price'))
        comparison = {(r['flight__departure_city'], r['flight__arrival_city']): r['total'] for r in previous}
    grouped = tickets.values('flight__departure_city', 'flight__arrival_city', 'cabin_class').annotate(
        **ticket_totals()
    ).order_by('flight__departure_city', 'flight__arrival_city', 'cabin_class')
    details = defaultdict(list)
    for row in grouped:
        key = (row['flight__departure_city'], row['flight__arrival_city'])
        details[key].append({'cabin_class': row['cabin_class'], **ticket_summary(row)})
    by_route = tickets.values('flight__departure_city', 'flight__arrival_city').annotate(
        **ticket_totals()
    ).order_by('-revenue', 'flight__departure_city', 'flight__arrival_city')
    route_rows = []
    for row in by_route:
        dep, arr = row['flight__departure_city'], row['flight__arrival_city']
        route_rows.append({'departure_city': dep, 'arrival_city': arr, 'cabins': details[dep, arr],
                           'growth': growth(row['revenue'], comparison.get((dep, arr))),
                           **ticket_summary(row)})
    methods = tickets.values('order__payment_method').annotate(**ticket_totals()).order_by('-revenue')
    trend = revenue_trend(tickets, unit)
    monthly = trend if unit == 'month' else revenue_trend(tickets, 'month')
    return {
        **summary, 'total_revenue': summary['revenue'], 'trend': trend,
        'monthly_trend': [{'month': row['date'][:7], 'revenue': row['revenue']} for row in monthly],
        'routes': [{'departure_city': r['flight__departure_city'], 'arrival_city': r['flight__arrival_city']}
                   for r in routes],
        'route_revenue': route_rows, 'cabin_distribution': cabin_sales(tickets),
        'payment_methods': [{'payment_method': r['order__payment_method'], 'count': r['order_count'],
                             'revenue': money(r['revenue'])} for r in methods]
    }


def seats():
    """合计可用运力后计算占座率，避免数据库整数除法和机型大小造成的偏差。"""
    return {'capacity_sum': Sum('capacity'), 'occupied': Sum(F('capacity') - F('available_seats'))}


def route_occupancy(flights):
    return (flights.exclude(status='canceled').values('departure_city', 'arrival_city')
            .annotate(count=Count('pk'), **seats()).order_by('-count', 'departure_city', 'arrival_city'))


def flight_report(params):
    start, end = sales_period(params)
    unit = time_unit(params)
    flights = within(Flight.objects.all(), 'departure_time', start, end)
    choices = flights.values('departure_city', 'arrival_city').order_by('departure_city', 'arrival_city').distinct()
    flights = route_filter(flights, params)
    operating = flights.exclude(status='canceled')
    tickets = sold_tickets().filter(flight_id__in=operating.values('pk'))
    summary = operating.aggregate(
        **seats(), flight_count=Count('pk'), recorded=Count('actual_departure_time'),
        on_time=Count('pk', filter=Q(actual_departure_time__lte=F('departure_time')))
    )
    ticket_stats = tickets.aggregate(**ticket_totals())
    by_route = tickets.values('flight__departure_city', 'flight__arrival_city').annotate(**ticket_totals())
    sales = {(r['flight__departure_city'], r['flight__arrival_city']): ticket_summary(r) for r in by_route}
    popular, revenue = [], []
    for route in route_occupancy(operating)[:10]:
        dep, arr = route['departure_city'], route['arrival_city']
        stats = sales.get((dep, arr), {'ticket_count': 0, 'order_count': 0, 'revenue': 0, 'avg_price': None})
        popular.append({**route, 'load_factor': percent(route['occupied'], route['capacity_sum']), **stats})
        revenue.append({'route': f'{dep} - {arr}', 'flight_count': route['count'], 'revenue': stats['revenue']})
    trend = tickets.annotate(bucket=INTERVALS[unit]('flight__departure_time')).values('bucket').annotate(
        passengers=Count('pk'), checked_in=Count('pk', filter=Q(checked_in=True))
    ).order_by('bucket')
    irregular = flights.filter(Q(status='canceled') | Q(actual_departure_time__gt=F('departure_time')))
    return {
        'routes': list(choices), 'popular_routes': popular, 'route_revenue': revenue,
        'flight_count': summary['flight_count'], 'avg_occupancy_rate': percent(summary['occupied'], summary['capacity_sum']),
        'ticket_count': ticket_stats['ticket_count'], 'average_price': ticket_summary(ticket_stats)['avg_price'],
        'price_distribution': cabin_sales(tickets),
        'punctuality': {
            'recorded': summary['recorded'], 'on_time': summary['on_time'],
            'rate': percent(summary['on_time'], summary['recorded']),
            'delayed': summary['recorded'] - summary['on_time'], 'canceled': flights.filter(status='canceled').count()
        },
        'passenger_trend': [{'date': r['bucket'].date().isoformat(), 'passengers': r['passengers'],
                             'checked_in': r['checked_in']} for r in trend],
        'irregular_flights': list(irregular.order_by('-departure_time', 'pk').values(
            'id', 'flight_number', 'departure_city', 'arrival_city', 'departure_time', 'actual_departure_time', 'status'
        )[:100])
    }


def booking_conversion(start, end):
    """仅对已登录、打开预订页并随后在该时段下单的用户进行去重统计。"""
    views = within(SystemLog.objects.filter(action='flight-booking-info', user__isnull=False),
                   'created_at', start, end)
    purchases = within(Order.objects.filter(
        user_id=OuterRef('user_id'), status__in=['paid', 'completed'], created_at__gte=OuterRef('created_at')
    ), 'created_at', start, end)
    viewed = views.values('user_id').distinct().count()
    booked = views.filter(Exists(purchases)).values('user_id').distinct().count()
    return {'viewed': viewed, 'booked': booked, 'rate': percent(booked, viewed)}


def realtime():
    """按分钟还原过去半小时的活动。未发生下单时转化率没有分母。"""
    now = timezone.localtime()
    last = now.replace(second=0, microsecond=0)
    first = last - timedelta(minutes=30)
    since = first - timedelta(minutes=10)
    events = SystemLog.objects.filter(created_at__range=(since, now))
    searches = (events.filter(action='flight-search').annotate(bucket=TruncMinute('created_at'))
                .values('bucket').annotate(total=Count('pk')))
    counts = {row['bucket']: row['total'] for row in searches}
    active = defaultdict(set)
    for stamp, user_id in (events.filter(user_id__isnull=False).annotate(bucket=TruncMinute('created_at'))
                           .values_list('bucket', 'user_id').distinct().iterator()):
        active[stamp].add(user_id)
    new_orders = list(Order.objects.filter(created_at__range=(since, now)).values_list('created_at', 'paid_at'))
    history = {'timestamps': [], 'online_users': [], 'conversion_rate': [], 'searches_per_minute': []}
    for offset in range(31):
        stamp = first + timedelta(minutes=offset)
        cutoff = min(now, stamp + timedelta(minutes=1))
        users = set().union(*(active[stamp - timedelta(minutes=j)] for j in range(5)))
        cohort = [paid for created, paid in new_orders if cutoff - timedelta(minutes=10) <= created < cutoff]
        paid_count = sum(1 for paid in cohort if paid and paid < cutoff)
        history['timestamps'].append(stamp.strftime('%H:%M'))
        history['online_users'].append(len(users))
        history['searches_per_minute'].append(counts.get(stamp, 0))
        history['conversion_rate'].append(percent(paid_count, len(cohort)))
    pending = Order.objects.filter(status='pending').filter(Q(expires_at__gt=now) | Q(expires_at__isnull=True))
    return {
        'current': {
            'online_users': history['online_users'][-1],
            'conversion_rate': history['conversion_rate'][-1],
            'searches_per_minute': history['searches_per_minute'][-1],
            'recent_order_count': len(cohort), 'pending_payments': pending.count(),
            'timestamp': now.strftime('%Y-%m-%d %H:%M:%S')
        },
        'history': history
    }


def overview(params):
    """本期及上个自然周期的同期数据。按日期汇总后补齐没有订单的日期。"""
    period = serializers.ChoiceField(choices=list(INTERVALS)).run_validation(params.get('period', 'week'))
    today = timezone.localdate()
    start = today
    if period == 'week':
        start -= timedelta(days=today.weekday())
    if period == 'month':
        start = today.replace(day=1)
    prev_end = start - timedelta(days=1)
    if period == 'month':
        prev_start = prev_end.replace(day=1)
    elif period == 'week':
        prev_start = start - timedelta(weeks=1)
    else:
        prev_start = prev_end
    prev_end = min(prev_end, prev_start + (today - start))
    lower = timezone.make_aware(datetime.combine(prev_start, time.min))
    upper = timezone.make_aware(datetime.combine(today, time.max))
    current = timezone.make_aware(datetime.combine(start, time.min))
    flights = within(Flight.objects.all(), 'departure_time', current, upper)
    orders = within(Order.objects.all(), 'created_at', current, upper)

    def grouped(qs, field, aggregate):
        groups = (within(qs, field, lower, upper).annotate(bucket=TruncDay(field))
                  .values('bucket').annotate(value=aggregate).order_by())
        return {r['bucket'].date(): r['value'] for r in groups}

    daily = {
        'flights': grouped(Flight.objects.all(), 'departure_time', Count('pk')),
        'users': grouped(User.objects.all(), 'date_joined', Count('pk')),
        'orders': grouped(Order.objects.all(), 'created_at', Count('pk')),
        'revenue': grouped(sold_tickets(), 'order__created_at', Sum('price'))
    }
    stats = {}
    for name, values in daily.items():
        total = sum(val for day, val in values.items() if day >= start)
        previous = sum(val for day, val in values.items() if prev_start <= day <= prev_end)
        stats[name] = money(total) if name == 'revenue' else total
        stats[name + 'Growth'] = growth(total, previous)

    days = [start + timedelta(days=d) for d in range((today - start).days + 1)]
    available = flights.exclude(status='canceled')
    destinations = available.values('arrival_city').annotate(total=Count('pk')).order_by('-total', 'arrival_city')
    popular = []
    other = 0
    for row in destinations:
        if len(popular) < 5:
            popular.append({'name': row['arrival_city'], 'value': row['total']})
        else:
            other += row['total']
    if other:
        popular.append({'name': '其他', 'value': other})
    utilization = available.values('is_international').annotate(**seats()).order_by('is_international')
    labels = dict(Order.ORDER_STATUS_CHOICES)
    return {
        'stats': stats,
        'period': {'start': start, 'end': today, 'previous_start': prev_start, 'previous_end': prev_end},
        'revenueData': [[d.isoformat(), money(daily['revenue'].get(d)), daily['orders'].get(d, 0)] for d in days],
        'userGrowthData': [[d.isoformat(), daily['users'].get(d, 0)] for d in days],
        'popularDestinations': popular,
        'seatUtilization': [{'name': '国际航线' if row['is_international'] else '国内航线',
                             'value': percent(row['occupied'], row['capacity_sum'])} for row in utilization],
        'orderStatusData': [{'name': labels.get(r['status'], r['status']), 'value': r['count']}
                            for r in orders.values('status').annotate(count=Count('pk')).order_by('status')],
        'bookingConversion': booking_conversion(current, upper)
    }
