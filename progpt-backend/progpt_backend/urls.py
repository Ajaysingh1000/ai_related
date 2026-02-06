from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.views.static import serve
from rest_framework import permissions
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
from django.conf.urls.static import static
from .health_check import HealthCheckView

# Define your schema view
schema_view = get_schema_view(
    openapi.Info(
        title='Progpt API',
        default_version='v1',
        description='Apis for progpt',
        terms_of_service='https://www.google.com/policies/terms/',
        contact=openapi.Contact(email='contact@yourapi.local'),
        license=openapi.License(name='BSD License'),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)

app_name = 'accounts'
urlpatterns = [
    path('auth/', include('accounts.urls')),
    path('projects/', include('projects.urls')),
    path('chat/', include('chatbot.urls')),
    path('admin/', admin.site.urls),
    path('analytics/', include('analytics.urls')),
    path(
        'swagger/',
        schema_view.with_ui('swagger', cache_timeout=0),
        name='schema-swagger-ui',
    ),
    path('health/', HealthCheckView.as_view(), name='health-check'),
    path('notifications/', include('notifications.urls')),
    # path('health/redis/', HealthCheckView.as_view(), {'check_type': 'redis'}, name='redis-health-check'),
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    path('super_admin/', include('super_admin.urls')),
]
