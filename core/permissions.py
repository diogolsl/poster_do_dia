from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import BasePermission


class BearerTokenAuthentication(TokenAuthentication):
    keyword = "Bearer"


class IsAdminStaff(BasePermission):
    message = "Acesso restrito a administradores autenticados."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_staff
        )
