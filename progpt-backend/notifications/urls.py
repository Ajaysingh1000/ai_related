from .views import LeadNotificationViewSet
from django.urls import path, include

urlpatterns = [
    path('configure-lead-notification/', LeadNotificationViewSet.as_view({'post': 'configure_notifications'}), name='configure_lead_notificationr'),
    path('get-lead-notifications-details/<uuid:project_id>/', LeadNotificationViewSet.as_view({'get': 'get_sales_details'}), name='get_sales_details'),
]
