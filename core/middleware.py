from .models import SystemLog
from django.utils import timezone
import logging
from django.http import JsonResponse

logger = logging.getLogger(__name__)


class SystemLogMiddleware:
    """汇总成功的搜索、预订页访问和已认证写操作，不保存请求体及查询参数。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith('/api/') or not 200 <= response.status_code < 300:
            return response
        user = getattr(request, 'user', None)
        user_id = user.pk if user and user.is_authenticated else None
        route = getattr(request.resolver_match, 'url_name', '') or ''
        if request.method == 'GET' and route in ('flight-search', 'flight-booking-info'):
            action = route
        elif user_id and request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            action = f"{request.method} {route or 'api'}"
        else:
            return response
        try:
            SystemLog.objects.create(
                user_id=user_id, action=action[:50],
                detail=str(response.status_code), ip_address=''
            )
        except Exception:
            logger.exception('写入操作日志失败')
        return response


class CORSMiddleware:
    """
    处理跨域请求的中间件
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        # 处理预检请求
        if request.method == 'OPTIONS':
            response = JsonResponse({})
            # 允许的HTTP方法
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, PATCH, OPTIONS"
            # 允许的请求头
            response["Access-Control-Allow-Headers"] = "Origin, X-Requested-With, Content-Type, Accept, Authorization, Cache-Control, Pragma"
            # 允许凭证
            response["Access-Control-Allow-Credentials"] = "true"
            # 允许所有来源
            response["Access-Control-Allow-Origin"] = request.headers.get('Origin', '*')
            # 预检请求的有效期（秒）
            response["Access-Control-Max-Age"] = "3600"
            return response
            
        response = self.get_response(request)
        
        # 为所有响应添加CORS头
        origin = request.headers.get('Origin')
        if origin:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Credentials"] = "true"
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, PATCH, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Origin, X-Requested-With, Content-Type, Accept, Authorization, Cache-Control, Pragma"
        
        return response 


class FlightStatusUpdateMiddleware:
    """
    航班状态自动更新中间件。
    
    在请求处理过程中定期检查并更新航班状态。
    使用缓存控制更新频率，避免每次请求都执行数据库操作。
    """
    
    # 更新间隔（秒）
    UPDATE_INTERVAL = 60
    
    # 上次更新时间（类变量，所有实例共享）
    _last_update = None
    
    def __init__(self, get_response):
        self.get_response = get_response
    
    def __call__(self, request):
        # 检查是否需要更新航班状态
        self._check_and_update()
        
        return self.get_response(request)
    
    def _check_and_update(self):
        """检查并执行航班状态更新"""
        now = timezone.now()
        
        # 检查是否超过更新间隔
        if (FlightStatusUpdateMiddleware._last_update is None or 
            (now - FlightStatusUpdateMiddleware._last_update).total_seconds() >= self.UPDATE_INTERVAL):
            
            try:
                from flight.services import FlightStatusService
                from booking.services import TimeoutService
                FlightStatusService.run_all_updates()
                # 每轮限制清理量，避免积压订单拖慢请求；并发时由订单锁和状态复核保证只释放一次。
                result = TimeoutService.process_all_expired_orders(limit=25)
                if result['failed']:
                    logger.warning('超时订单有 %s 笔未处理，下一轮将复核', result['failed'])
                FlightStatusUpdateMiddleware._last_update = now
            except Exception as e:
                logger.error(f"航班状态更新失败: {e}")
