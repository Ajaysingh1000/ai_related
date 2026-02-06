from django.contrib import admin
from django.urls import path


from analytics.apis import AnalyticsView, ResponseReportView

urlpatterns = [
    path('<uuid:project_id>/', AnalyticsView.as_view()),
    path('<uuid:project_id>/response-report/', ResponseReportView.as_view()),
]
