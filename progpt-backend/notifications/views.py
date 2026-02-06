from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication

from .models import LeadNotification, LeadTypeOption, LeadType
from .serializers import LeadNotificationSerializer
from projects.models import Project
from chatbot.models import ProjectLead, LeadUser
from progpt_backend.constant import CUSTOM_PLAN, PREMIUM_PLAN
from notifications.send_lead_notification_cron import send_lead_notifications_cron
from accounts.models import Profile
from django.utils import timezone
from progpt_backend.custom_permissions import IsMainPlatformUser


class LeadNotificationViewSet(viewsets.ModelViewSet):
    queryset = LeadNotification.objects.all()
    serializer_class = LeadNotificationSerializer
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get_permissions(self):
        if self.action == 'send_lead_notifications':
            return [AllowAny()]  # No authentication required for this function
        return super().get_permissions()

    @action(detail=False, methods=['post'])
    def configure_notifications(self, request):
        try:
            data = request.data
            project_id = data.get("project_id")
            try:
                project = Project.objects.get(id=project_id)
            except Project.DoesNotExist:
                return Response({"error": "Invalid project ID."}, status=status.HTTP_400_BAD_REQUEST)

            org_owner_profile = Profile.objects.filter(created_organization_id=project.organization.id).first()
            if org_owner_profile.subscription.plan_name.name not in [CUSTOM_PLAN, PREMIUM_PLAN]:
                return Response({"error": "This feature is only available for premium or custom organizations"}, status=status.HTTP_403_FORBIDDEN)
            emails = set(data.get("email", []))  # Convert to set for easy comparison
            lead_types = set(data.get("lead_types", []))  # Convert to set
            enabled = data.get("is_enabled", True)
            time_period = data.get("time_period", "1_days")
            valid_time_periods = ["1_days", "2_days", "7_days", "14_days", "30_days", "90_days", "180_days"]
            if time_period not in valid_time_periods:
                return Response({"error": f"Invalid time period. Must be one of {', '.join(valid_time_periods)}"}, status=status.HTTP_400_BAD_REQUEST)

            valid_lead_types = {lt[0] for lt in LeadType.choices}
            if not lead_types.issubset(valid_lead_types):
                return Response({"error": "Invalid lead type(s) provided."}, status=status.HTTP_400_BAD_REQUEST)

            existing_notifications = LeadNotification.objects.filter(project=project)
            existing_emails = set(existing_notifications.values_list("email", flat=True))

            emails_to_remove = existing_emails - emails
            emails_to_add_or_update = emails

            LeadNotification.objects.filter(email__in=emails_to_remove, project=project).delete()

            for email in emails_to_add_or_update:
                defaults = {
                    "is_enabled": enabled,
                    "time_period": time_period,
                }
                if not LeadNotification.objects.filter(email=email, project=project).exists():
                    defaults["last_sent_at"] = timezone.now()
                notification, created = LeadNotification.objects.update_or_create(email=email, project=project, defaults=defaults)

                lead_type_objs = [LeadTypeOption.objects.get_or_create(name=lt)[0] for lt in lead_types]
                notification.lead_types.set(lead_type_objs)  # **Replace old lead types**

            leads = LeadNotification.objects.filter(lead_types__name__in=lead_types, project=project).distinct()

            return Response({"message": "Notifications configured successfully!", "leads": LeadNotificationSerializer(leads, many=True).data}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"error": "An unexpected error occurred.", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=False, methods=['get'])
    def get_sales_details(self, request, project_id):
        try:
            project_id = project_id
            if not project_id:
                return Response({"error": "Project ID is required."}, status=status.HTTP_400_BAD_REQUEST)

            if not Project.objects.filter(id=project_id).exists():
                return Response({"error": "Agent does not exists."}, status=status.HTTP_400_BAD_REQUEST)

            notifications = LeadNotification.objects.filter(project=project_id)
            if not notifications.exists():
                response_data = {"email": [], "lead_types": [], "is_enabled": False, "time_period": "1_days"}
            else:
                response_data = {"email": list(notifications.values_list("email", flat=True)), "lead_types": list(set(notifications.values_list("lead_types__name", flat=True))), "is_enabled": notifications.first().is_enabled, "time_period": notifications.first().time_period}

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"error": "An unexpected error occurred.", "details": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
