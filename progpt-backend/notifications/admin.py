from django.contrib import admin
from .models import LeadNotification, LeadTypeOption


@admin.register(LeadNotification)
class LeadNotificationAdmin(admin.ModelAdmin):
    list_display = ('email', 'is_enabled', 'created_at', 'updated_at')
    list_filter = ('is_enabled', 'created_at')
    search_fields = ('email',)
    filter_horizontal = ('lead_types',)  # For better ManyToManyField UI


@admin.register(LeadTypeOption)
class LeadTypeOptionAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)
