"""兼容旧版 DRF Token，新的网页登录按浏览器会话单独失效。"""
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from django.db import transaction
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed

from .models import LoginSession, User


def device_name(agent):
    browsers = [('Edg/', 'Edge'), ('Firefox/', 'Firefox'), ('FxiOS/', 'Firefox'),
                ('Chrome/', 'Chrome'), ('CriOS/', 'Chrome'), ('Safari/', 'Safari')]
    platforms = [('Android', 'Android'), ('iPhone', 'iPhone'), ('iPad', 'iPad'),
                 ('Windows', 'Windows'), ('Macintosh', 'macOS'), ('Linux', 'Linux')]
    browser = next((name for mark, name in browsers if mark in agent), '其他客户端')
    platform = next((name for mark, name in platforms if mark in agent), '')
    return ' · '.join(filter(None, (browser, platform)))


def fingerprint(key):
    return sha256(key.encode('utf-8')).hexdigest()


@transaction.atomic
def issue_session(user, request, remember):
    if not User.objects.select_for_update().filter(
        pk=user.pk, password=user.password, is_active=True
    ).exists():
        raise AuthenticationFailed('账号已变更，请重新登录')
    now = timezone.now()
    user.login_sessions.filter(expires_at__lte=now).delete()
    key = 'ifly_' + token_urlsafe(32)
    session = user.login_sessions.create(
        digest=fingerprint(key), device=device_name(request.headers.get('User-Agent', '')),
        expires_at=now + timedelta(days=30 if remember else 1)
    )
    User.objects.filter(pk=user.pk).update(last_login=now)
    return key, session.expires_at


def revoke_all(user):
    user.login_sessions.all().delete()
    Token.objects.filter(user=user).delete()


class SessionTokenAuthentication(TokenAuthentication):
    def authenticate_credentials(self, key):
        if not key.startswith('ifly_'):
            return super().authenticate_credentials(key)
        now = timezone.now()
        try:
            session = LoginSession.objects.select_related('user').get(
                digest=fingerprint(key), expires_at__gt=now, user__is_active=True
            )
        except LoginSession.DoesNotExist:
            raise AuthenticationFailed('登录已失效，请重新登录')
        threshold = now - timedelta(minutes=1)
        if session.last_seen_at < threshold:
            LoginSession.objects.filter(pk=session.pk, last_seen_at__lt=threshold).update(last_seen_at=now)
        return session.user, session
