from django.contrib import admin
from .models import Ticket, SuperAgentMap, SuperAgentCustomization


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ['title', 'profile', 'contact_type', 'created_at', 'updated_at']
    list_filter = ['contact_type', 'created_at']
    search_fields = ['title', 'description', 'profile__user__email']
    readonly_fields = ['created_at', 'updated_at']
    ordering = ['-created_at']


@admin.register(SuperAgentMap)
class SuperAgentMapAdmin(admin.ModelAdmin):
    list_display = ['assigned_orgs', 'agent', 'assigned_at', 'updated_at']
    list_filter = ['assigned_at']
    search_fields = ['agent__name', 'assigned_orgs__name', 'assigned_orgs__id']
    readonly_fields = ['assigned_at']
    ordering = ['-assigned_at']


@admin.register(SuperAgentCustomization)
class SuperAgentCustomizationAdmin(admin.ModelAdmin):
    list_display = ['alias_name', 'is_sharing_enabled', 'is_embedded_enabled', 'is_sound_enabled', 'is_collecting_leads', 'is_voice_input_enabled', 'is_image_video_response_enabled']
    list_filter = ['is_sharing_enabled', 'is_embedded_enabled', 'is_sound_enabled', 'is_collecting_leads', 'is_voice_input_enabled', 'is_image_video_response_enabled']
    search_fields = ['alias_name']
    ordering = ['alias_name']
