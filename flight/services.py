"""
航班服务模块。

提供航班状态自动更新、通知发送等业务逻辑。
"""
import logging
from django.db import transaction
from django.utils import timezone

from notifications.models import Notification

from .models import Flight, FlightSubscription

logger = logging.getLogger(__name__)


def notify_subscribers(flight_ids):
    """只向订阅人发站内通知，与航班更新在同一事务内完成。"""
    subscriptions = FlightSubscription.objects.filter(flight_id__in=flight_ids).select_related('flight')
    notices = []
    for subscription in subscriptions.iterator():
        flight = subscription.flight
        departure = timezone.localtime(flight.departure_time).strftime('%Y-%m-%d %H:%M')
        arrival = timezone.localtime(flight.arrival_time).strftime('%Y-%m-%d %H:%M')
        details = []
        if flight.gate:
            details.append('登机口 ' + flight.gate)
        for label, stamp in [('实际起飞', flight.actual_departure_time), ('实际到达', flight.actual_arrival_time)]:
            if stamp:
                details.append(label + timezone.localtime(stamp).strftime(' %Y-%m-%d %H:%M'))
        notices.append(Notification(
            user_id=subscription.user_id, notif_type='flight',
            title=f'{flight.flight_number} 航班动态更新',
            message=(f'{flight.departure_city}至{flight.arrival_city}的航班 {flight.flight_number} '
                     f'当前状态为{flight.get_status_display()}。计划起飞 {departure}，计划到达 {arrival}（北京时间）。'
                     + '，'.join(details)),
        ))
    if notices:
        Notification.objects.bulk_create(notices, batch_size=500)


class FlightStatusService:
    """航班状态管理服务"""
    
    @classmethod
    @transaction.atomic
    def update_departed_flights(cls) -> int:
        """
        将已过起飞时间的航班标记为已起飞。
        
        Returns:
            更新的航班数量
        """
        now = timezone.now()
        flights = Flight.objects.filter(
            departure_time__lte=now,
            status__in=['scheduled', 'full']
        )
        # 只通知这次真正由待起飞状态转为已起飞的航班。
        ids = list(flights.select_for_update().values_list('pk', flat=True))
        if not ids:
            return 0
        count = flights.filter(pk__in=ids).update(status='departed', updated_at=now)
        notify_subscribers(ids)
        
        if count > 0:
            logger.info(f"已将 {count} 个航班状态更新为已起飞")
        
        return count
    
    @classmethod
    def update_full_flights(cls) -> int:
        """
        将座位售罄的航班标记为已满。
        
        Returns:
            更新的航班数量
        """
        flights = Flight.objects.filter(
            available_seats=0,
            status='scheduled'
        )
        count = flights.update(status='full')
        
        if count > 0:
            logger.info(f"已将 {count} 个航班状态更新为已满")
        
        return count
    
    @classmethod
    def restore_available_flights(cls) -> int:
        """
        将有空位但状态为已满的航班恢复为正常。
        
        Returns:
            更新的航班数量
        """
        flights = Flight.objects.filter(
            available_seats__gt=0,
            status='full'
        )
        count = flights.update(status='scheduled')
        
        if count > 0:
            logger.info(f"已将 {count} 个航班状态恢复为正常")
        
        return count
    
    @classmethod
    def run_all_updates(cls) -> dict:
        """
        执行所有状态更新任务。
        
        Returns:
            各任务更新数量的字典
        """
        results = {
            'departed': cls.update_departed_flights(),
            'full': cls.update_full_flights(),
            'restored': cls.restore_available_flights(),
        }
        
        total = sum(results.values())
        if total > 0:
            logger.info(f"航班状态更新完成: {results}")
        
        return results
    
    @classmethod
    def get_status_summary(cls) -> dict:
        """
        获取航班状态统计摘要。
        
        Returns:
            各状态航班数量
        """
        from django.db.models import Count
        
        stats = Flight.objects.values('status').annotate(count=Count('id'))
        return {item['status']: item['count'] for item in stats}
