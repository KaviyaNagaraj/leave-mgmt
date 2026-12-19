from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import User


class IsHR(BasePermission):
    message = "Only HR can perform this action."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role == User.Role.HR)


class IsManagerOrHR(BasePermission):
    message = "Only managers or HR can perform this action."

    def has_permission(self, request, view):
        u = request.user
        return bool(
            u and u.is_authenticated and u.role in (User.Role.MANAGER, User.Role.HR)
        )


class IsHROrReadOnly(BasePermission):
    message = "Only HR can modify this resource."

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        return request.method in SAFE_METHODS or u.role == User.Role.HR
