"""隔离开发示例数据，避免向业务库写入随机排班、订单或测试账号。"""
from django.conf import settings
from django.core.management.base import CommandError
from django.db import connection


def require_demo_database():
    expected = settings.BASE_DIR / 'db.demo.sqlite3'
    if not (settings.DEBUG and getattr(settings, 'DEMO_DATA', False)
            and connection.vendor == 'sqlite' and connection.settings_dict['NAME'] == expected
            and not expected.is_symlink() and (not expected.exists() or expected.stat().st_nlink == 1)):
        raise CommandError('示例数据仅可写入独立开发库，请使用 --settings=iFly.settings_demo 执行。')
