from rest_framework import permissions


def is_app_admin(user):
    """业务管理员和 Django 超级用户均可进入业务后台。"""
    return bool(user and user.is_authenticated and
                (user.is_superuser or user.role == 'admin'))


class IsAdminUser(permissions.BasePermission):
    """
    仅允许管理员用户访问
    """
    def has_permission(self, request, view):
        return is_app_admin(request.user)


class IsOwnerOrAdmin(permissions.BasePermission):
    """
    仅允许对象的所有者或管理员访问
    """
    def has_object_permission(self, request, view, obj):
        # 管理员具有完全访问权限
        if is_app_admin(request.user):
            return True
            
        # 检查对象的所有者
        if hasattr(obj, 'user'):
            return obj.user == request.user
        return obj == request.user


class IsPassengerOwnerOrAdmin(permissions.BasePermission):
    """
    仅允许乘客信息的所有者或管理员访问
    """
    def has_object_permission(self, request, view, obj):
        # 管理员具有完全访问权限
        if is_app_admin(request.user):
            return True
            
        # 检查乘客信息的所有者
        return obj.user == request.user
