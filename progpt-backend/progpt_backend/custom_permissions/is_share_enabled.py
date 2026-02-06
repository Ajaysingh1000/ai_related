from rest_framework.permissions import BasePermission
from django.contrib.auth.models import AnonymousUser
from projects.models import ApiKey, ProjectSetting


class IsShareAuthenticated(BasePermission):

    def has_permission(self, request, view):
        try:
            if bool(request.user and request.user.is_authenticated):
                return True
            if not isinstance(request.user, AnonymousUser) or not isinstance(request.auth, ApiKey):
                return False

            project_setting = ProjectSetting.objects.get(project=request.auth.project)
            return project_setting.is_sharing_enabled
        except Exception as e:
            print(str(e))
            return False
