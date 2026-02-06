from rest_framework.permissions import BasePermission
from accounts.models import Profile


class IsEndUser(BasePermission):
    """
    Permission that only allows end users.
    """

    message = 'Access denied. End users only.'

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        try:
            profile = Profile.objects.get(user=request.user)
            return profile.is_end_user
        except Profile.DoesNotExist:
            return False


class AllowBothUserTypes(BasePermission):
    """Allows both main users and end users"""

    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated
