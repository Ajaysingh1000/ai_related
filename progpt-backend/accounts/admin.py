from django.contrib import admin

from .models import Profile, PlansAndFeature, OrganizationMember, Organization, InvitationToken, FeatureAccess, MicrosoftAppConfigSSO, MicrosoftAppConfigSSOUser, CaptchaConfig


class ProfileAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'subscription',
        'free_plan_used',
        'is_plan_expired',
        'is_canceled_monthly_pay',
        'is_query_limit_expired',
        'is_changing_plan',
        'can_share_chat',
    )
    search_fields = (
        'user__email',
        'user__first_name',
        'user__last_name',
        'address',
        'billing_address',
        'subscription__plan_name__name',
    )


class PlansAndFeatureAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'price',
        'allowed_no_of_projects',
        'allowed_no_of_content',
        'allowed_no_of_queries',
        'is_call_support_enabled',
        'can_change_branding',
        'can_show_attachments',
        'can_memorize',
        'can_get_response_from_gpt',
        'can_learn_info',
    )
    search_fields = ('name', 'price', 'sub_text', 'plan_data_message')


class OrganizationAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'created_at')
    search_fields = ('id', 'name')
    list_filter = ('created_at',)


class OrganizationMemberAdmin(admin.ModelAdmin):
    list_display = ('id', 'organization', 'user', 'role', 'invitation_accepted')
    search_fields = ('organization__name', 'user__user__email')
    list_filter = ('role', 'invitation_accepted')


class InvitationTokenAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'inviter',
        'invitee_email',
        'organization_member_id',
        'project_member_id',
        'created_at',
    )
    search_fields = ('inviter__email', 'invitee_email')
    list_filter = ('created_at',)


class FeatureAccessAdmin(admin.ModelAdmin):
    list_display = (
        'profile_user',
        'plan_name',
        'price',
    )

    search_fields = ('plan_name__name', 'profile_user__user__email')


class MicrosoftAppConfigSSOAdmin(admin.ModelAdmin):
    list_display = ('organization', 'tenant_id', 'application_id', 'application_secret', 'redirect_uri', 'created_at')
    search_fields = ('organization__name', 'tenant_id', 'application_id', 'application_secret')


class MicrosoftAppConfigSSOUserAdmin(admin.ModelAdmin):
    list_display = ('tenant', 'user', 'oid', 'email', 'name')
    search_fields = ('tenant__tenant_id', 'user__email', 'oid', 'email', 'name')


class CaptchaConfigAdmin(admin.ModelAdmin):
    list_display = ('organization', 'is_captcha_enabled')
    search_fields = ('organization__name',)
    list_filter = ('is_captcha_enabled',)


admin.site.register(Profile, ProfileAdmin)
admin.site.register(PlansAndFeature, PlansAndFeatureAdmin)
admin.site.register(OrganizationMember, OrganizationMemberAdmin)
admin.site.register(InvitationToken, InvitationTokenAdmin)
admin.site.register(Organization, OrganizationAdmin)
admin.site.register(FeatureAccess, FeatureAccessAdmin)
admin.site.register(MicrosoftAppConfigSSO, MicrosoftAppConfigSSOAdmin)
admin.site.register(MicrosoftAppConfigSSOUser, MicrosoftAppConfigSSOUserAdmin)
admin.site.register(CaptchaConfig, CaptchaConfigAdmin)
