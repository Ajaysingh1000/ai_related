from django.contrib import admin
from .models import ChatConversation, ChatMessage, ChatUnanswered, TeamsConversationState, LeadUser, ProjectLead


# Register your models here.
class ChatMessageInline(admin.StackedInline):
    model = ChatMessage
    verbose_name_plural = 'ChatMessage'


class ChatConversationAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'user',
        'project',
        'conversation_name',
        'name_show',
        'created_at',
        'updated_at',
    )
    search_fields = (
        'id',
        'user__email',
        'project__name',
        'conversation_name',
        'name_show',
    )
    inlines = (ChatMessageInline,)


class ChatMessageAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'conversation',
        'user_message',
        'bot_message',
        'created_at',
    )
    search_fields = (
        'id',
        'conversation__conversation_name',
        'user_message',
        'bot_message',
        'created_at',
    )


class ChatUnansweredAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'project',
        'question',
    )
    search_fields = (
        'id',
        'project__user__email',
        'project__name',
        'question',
    )


class TeamsConversationStateAdmin(admin.ModelAdmin):
    list_display = (
        'user_email',
        'project_name',
        'project_id',
        'last_updated',
    )
    search_fields = (
        'user_email',
        'project_name',
        'project_id',
    )
    ordering = ('-last_updated',)


class LeadUserAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'phone_number', 'score', 'type')
    search_fields = ('email', 'phone_number')


class ProjectLeadAdmin(admin.ModelAdmin):
    list_display = (
        'lead_id',
        'project',
        'created_at',
    )
    search_fields = (
        'lead__email',
        'lead__phone_number',
        'project__name',
    )
    ordering = ('-created_at',)


admin.site.register(ChatConversation, ChatConversationAdmin)
admin.site.register(ChatMessage, ChatMessageAdmin)
admin.site.register(ChatUnanswered, ChatUnansweredAdmin)
admin.site.register(TeamsConversationState, TeamsConversationStateAdmin)
admin.site.register(LeadUser, LeadUserAdmin)
admin.site.register(ProjectLead, ProjectLeadAdmin)
