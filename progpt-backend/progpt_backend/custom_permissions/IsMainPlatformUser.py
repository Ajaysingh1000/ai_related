from rest_framework.permissions import BasePermission
from accounts.models import Profile


class IsMainPlatformUser(BasePermission):
    """
    Permission that only allows main platform users.
    """

    message = 'Access denied. Main platform users only.'

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        try:
            profile = Profile.objects.get(user=request.user)
            return not profile.is_end_user  # Main user = not end user
        except Profile.DoesNotExist:
            return False


# class IsMainPlatformUserOrEndUser(BasePermission):
#     """
#     Permission that allows both main platform users and end users.
#     You can check request.user.auth_type in your view to determine the user type.
#     """
#     message = 'Access denied. Main platform users only.'

#     def has_permission(self, request, view):
#         if not request.user or not request.user.is_authenticated:
#             return False

#         try:
#             profile = Profile.objects.get(user=request.user)
#             return not profile.is_end_user  # Main user = not end user
#         except Profile.DoesNotExist:
#             return False
