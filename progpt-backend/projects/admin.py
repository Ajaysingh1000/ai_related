from django.contrib import admin

from .models import Project, ProjectSetting, EventLog, DataSource, ProjectMember, DataChunkProcess, ChatBotConfiguration, SlackIntegration, ApiKey, MicrosoftToken, GoogleDriveToken, BucketData, McpProvider, ProjectMcpBinding, Tag


# Register your models here.
class ProjectSettingInline(admin.StackedInline):
    model = ProjectSetting
    verbose_name_plural = 'Project'


class MediaSettingInline(admin.StackedInline):
    model = EventLog
    verbose_name_plural = 'Media'


class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'name',
        'user',
        'marketplace_public',
        'is_sa_agent',
        'is_active',
    )
    search_fields = (
        'id',
        'name',
        'user__email',
    )
    list_filter = ('is_active', 'is_sa_agent', 'marketplace_public', 'created_at')
    filter_horizontal = ('allowed_plans', 'allowed_organizations')
    inlines = (ProjectSettingInline, MediaSettingInline)


class EventLogAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'project',
        'event_type',
    )
    search_fields = (
        'project__name',
        'project__user__email',
    )


class DataSourceAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', '_data_url', 'crawled_status', 'type', 'crawl_duration')
    search_fields = (
        'id',
        'project__name',
        'project__user__email',
        'data_url',
        'name',
        'crawled_status',
        'type',
    )


class ProjectSettingAdmin(admin.ModelAdmin):
    list_display = (
        'project',
        'is_progpt_branding_enabled',
        'is_citation_show_enabled',
        'is_sharing_enabled',
        'is_memorization_enabled',
        'is_gpt_response_enabled',
        'theme_color',
        'is_collecting_leads',
        'is_voice_input_enabled',
        'is_image_video_response_enabled',
    )
    search_fields = (
        'project__name',
        'project__user__email',
        'is_progpt_branding_enabled',
        'is_citation_show_enabled',
        'is_sharing_enabled',
        'is_memorization_enabled',
        'is_gpt_response_enabled',
        'theme_color',
    )


class ProjectMemberAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', 'user', 'role', 'organization')
    search_fields = ('project__name', 'user__email')


class ChatBotConfigurationAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'application_id',
        'application_secret',
        'tenant_id',
        'project',
        'type',
        'url',
    )


class DataProcessAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'chunk_index',
        'start_page',
        'end_page',
        'status',
    )
    search_fields = ('name', 'data_url', 'status', 'website_response_status')


class SlackIntegrationAdmin(admin.ModelAdmin):
    list_display = (
        'workspace_id',
        'slack_access_token',
        'bot_user_id',
        'team_name',
        'created_at',
    )
    search_fields = ('workspace_id', 'team_name')


class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'key', 'project', 'api_type', 'created_at')
    search_fields = ('name', 'key')
    readonly_fields = ('key', 'created_at', 'project')
    ordering = ('-created_at',)


class MicrosoftTokenAdmin(admin.ModelAdmin):
    list_display = ('user', 'user_email', 'access_token', 'refresh_token', 'expires_at', 'created_at')
    search_fields = ('user', 'user_email')
    readonly_fields = ('user', 'user_email')


class GoogleDriveTokenAdmin(admin.ModelAdmin):
    list_display = ('user_email', 'expires_at')
    search_fields = ('user_email',)
    readonly_fields = ('user_email',)


class BucketDataAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', 'bucket_name', 'aws_region', 'user', 'is_active', 'created_at')
    search_fields = ('bucket_name', 'project__name', 'user__email')
    list_filter = ('is_active', 'aws_region', 'created_at')
    readonly_fields = ('id', 'created_at', 'updated_at')
    ordering = ('-created_at',)


class McpProviderAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'protocol', 'host', 'port', 'is_active', 'created_at')
    search_fields = ('name', 'host')
    list_filter = ('protocol', 'is_active', 'created_at')
    readonly_fields = ('created_at', 'updated_at')
    ordering = ('-created_at',)


class ProjectMcpBindingAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', 'mcp_provider', 'created_at', 'is_enabled')
    search_fields = ('project__name', 'mcp_provider__name')
    list_filter = ('is_enabled', 'created_at')


class TagAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)


admin.site.register(Tag, TagAdmin)
admin.site.register(Project, ProjectAdmin)
admin.site.register(ProjectSetting, ProjectSettingAdmin)
admin.site.register(DataSource, DataSourceAdmin)
admin.site.register(EventLog, EventLogAdmin)
admin.site.register(ProjectMember, ProjectMemberAdmin)
admin.site.register(ChatBotConfiguration, ChatBotConfigurationAdmin)
admin.site.register(DataChunkProcess, DataProcessAdmin)
admin.site.register(SlackIntegration, SlackIntegrationAdmin)
admin.site.register(ApiKey, ApiKeyAdmin)
admin.site.register(MicrosoftToken, MicrosoftTokenAdmin)
admin.site.register(GoogleDriveToken, GoogleDriveTokenAdmin)
admin.site.register(BucketData, BucketDataAdmin)
admin.site.register(McpProvider, McpProviderAdmin)
admin.site.register(ProjectMcpBinding, ProjectMcpBindingAdmin)
