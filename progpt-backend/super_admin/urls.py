from django.urls import path
from super_admin.apis.plans_and_features import PlansAndFeatureAPIView
from super_admin.apis.customers import CustomerAPIView
from super_admin.apis.organization import OrganizationAPIView, OrganizationMemberAPIView
from super_admin.apis.ticket import TicketAPIView
from super_admin.apis.super_admin_login import SuperAdminLoginAPIView
from super_admin.apis.sa_users import SuperAdminUsersAPIView
from super_admin.apis.agents import SuperAdminAgentAPIView, GrantMarketplaceAccess, SuperAdminAgentListAPIView, SuperAdminAgentDataUploadAPIView, UpdateSuperAgentSettings, SuperAgentDataSourceList
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)

app_name = 'super_admin'


urlpatterns = [
    path('login/', SuperAdminLoginAPIView.as_view(), name='super-admin-login'),
    path('token', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh', TokenRefreshView.as_view(), name='token_refresh'),
    path('token/verify', TokenVerifyView.as_view(), name='token_verify'),
    path('plans/', PlansAndFeatureAPIView.as_view(), name='plans-list-create'),
    path('plans/<int:pk>/', PlansAndFeatureAPIView.as_view(), name='plans-detail'),
    path('customers/', CustomerAPIView.as_view(), name='customers-list'),
    path('customers/<int:pk>/', CustomerAPIView.as_view(), name='customers-detail'),
    path('organizations/', OrganizationAPIView.as_view(), name='organizations-list-create'),
    path('organizations/<uuid:pk>/', OrganizationAPIView.as_view(), name='organizations-detail'),
    path('organization-members/', OrganizationMemberAPIView.as_view(), name='organization-members-list'),
    path('organization-members/<int:pk>/', OrganizationMemberAPIView.as_view(), name='organization-members-detail'),
    path('tickets/', TicketAPIView.as_view(), name='tickets-list-create'),
    path('tickets/<int:pk>/', TicketAPIView.as_view(), name='tickets-detail'),
    path('users/', SuperAdminUsersAPIView.as_view(), name='super-admin-users-list-create'),
    path('users/<int:pk>/', SuperAdminUsersAPIView.as_view(), name='super-admin-user-details'),
    path('agents/', SuperAdminAgentAPIView.as_view(), name='super-admin-projects'),
    path('agents/<uuid:agent_id>/', SuperAdminAgentAPIView.as_view(), name='super-admin-agent-update'),
    path('grant-marketplace-access/', GrantMarketplaceAccess.as_view(), name='grant-marketplace-access'),
    path('create-agent/', SuperAdminAgentListAPIView.as_view(), name='super-admin-agents-list'),
    path('create-agent/<uuid:agent_id>/', SuperAdminAgentListAPIView.as_view(), name='super-admin-agent-detail'),
    path('agents-data-upload/<uuid:agent_id>/', SuperAdminAgentDataUploadAPIView.as_view(), name='super-admin-agents-data-upload'),
    path('agents/settings/<uuid:agent_id>/', UpdateSuperAgentSettings.as_view(), name='update-super-agent-settings'),
    path('agents/data-sources/<uuid:agent_id>/', SuperAgentDataSourceList.as_view(), name='super-agent-data-sources'),
]
