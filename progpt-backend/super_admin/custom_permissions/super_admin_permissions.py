from rest_framework.permissions import BasePermission
from django.contrib.auth.models import Group


class IsSuperAdminGroup(BasePermission):
    """
    Custom permission to check if user belongs to 'super admin' group.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        try:
            return request.user.groups.filter(name='super admin').exists()
        except Group.DoesNotExist:
            return False
