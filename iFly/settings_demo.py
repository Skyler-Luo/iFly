"""只在显式选择演示配置时使用独立数据库。"""
from .settings import *  # noqa: F403

DEMO_DATA = True
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.demo.sqlite3',
    }
}
