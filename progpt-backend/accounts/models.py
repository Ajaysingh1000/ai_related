import uuid
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from .const import PLAN_DEFAULTS
from django.core.exceptions import ValidationError
from rest_framework.authtoken.models import Token as BaseToken
import secrets

# class EndUserToken(models.Model):
#     # Explicitly define the primary key
#     id = models.AutoField(primary_key=True)
#     key = models.CharField(max_length=64, unique=True)
#     user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='end_user_tokens')
#     created = models.DateTimeField(auto_now_add=True)
#     expires_at = models.DateTimeField()

#     def save(self, *args, **kwargs):
#         if not self.key:
#             self.key = secrets.token_urlsafe(48)
#         if not self.expires_at:
#             self.expires_at = timezone.now() + timezone.timedelta(days=30)
#         super().save(*args, **kwargs)

#     def is_expired(self):
#         return timezone.now() > self.expires_at

#     def __str__(self):
#         return f'EndUserToken for {self.user.email}'


class PlansAndFeature(models.Model):
    name = models.CharField(max_length=100, unique=True)
    allowed_no_of_projects = models.IntegerField(default=1)
    allowed_no_of_content = models.IntegerField(default=1000000)
    allowed_no_of_queries = models.IntegerField(default=100)
    allowed_no_of_suburls = models.IntegerField(default=0)
    allowed_no_of_conversations = models.IntegerField(default=10)
    allowed_no_of_members = models.IntegerField(default=1)
    plan_data_message = models.JSONField(default=list, null=True)
    sub_text = models.CharField(max_length=100, null=True)
    price = models.CharField(max_length=100, null=True)
    is_call_support_enabled = models.BooleanField(default=False)
    can_change_branding = models.BooleanField(default=False)
    can_show_attachments = models.BooleanField(default=False)
    can_memorize = models.BooleanField(default=False)
    can_get_response_from_gpt = models.BooleanField(default=False)
    can_learn_info = models.BooleanField(default=False)
    can_access_url = models.BooleanField(default=False)
    can_access_files = models.BooleanField(default=False)
    can_access_sitemap = models.BooleanField(default=False)
    can_access_confluence = models.BooleanField(default=False)
    can_access_amazon_s3 = models.BooleanField(default=False)
    can_access_google_drive = models.BooleanField(default=False)
    can_access_one_drive = models.BooleanField(default=False)
    can_access_recrawling = models.BooleanField(default=False)
    can_access_support_agent = models.BooleanField(default=False)
    can_access_sales_assistant = models.BooleanField(default=False)
    can_access_onboarding_guide = models.BooleanField(default=False)
    can_access_learning_coach_tutor = models.BooleanField(default=False)
    can_access_hr_assistant = models.BooleanField(default=False)
    can_access_receptionist_front_desk_agent = models.BooleanField(default=False)
    can_access_event_assistant = models.BooleanField(default=False)
    can_access_product_expert = models.BooleanField(default=False)
    can_access_feedback_collector = models.BooleanField(default=False)
    can_access_custom_persona = models.BooleanField(default=False)
    can_access_shared_link = models.BooleanField(default=False)
    can_access_website = models.BooleanField(default=False)
    can_access_mobile_app = models.BooleanField(default=False)
    can_access_ms_team = models.BooleanField(default=False)
    can_access_slack = models.BooleanField(default=False)
    can_access_openai = models.BooleanField(default=False)
    can_access_azure = models.BooleanField(default=False)
    can_access_bedrock = models.BooleanField(default=False)
    can_access_anthropic = models.BooleanField(default=False)
    can_access_conversation = models.BooleanField(default=False)
    can_access_voice_input = models.BooleanField(default=False)
    can_access_image_video = models.BooleanField(default=False)
    can_access_sound_notification = models.BooleanField(default=False)
    can_access_lead_generation = models.BooleanField(default=False)
    can_access_citation = models.BooleanField(default=False)
    can_access_branding = models.BooleanField(default=False)
    can_access_logs = models.BooleanField(default=False)
    can_access_support_desk = models.BooleanField(default=False)
    can_access_help = models.BooleanField(default=False)
    can_access_conversation_plateform = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    # accessible_super_agents = models.JSONField(default=list, blank=True)  # List of super agent IDs accessible to this plan

    def __str__(self):
        return self.name


class Organization(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, unique=True, null=True)
    owner = models.IntegerField(blank=True, null=True)  # its profile id
    subdomain = models.CharField(max_length=255, unique=True)
    logo = models.CharField(max_length=1000, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    model_status = models.JSONField(default=dict)
    is_active = models.BooleanField(default=False)

    # def save(self, *args, **kwargs):
    #     if self.owner and not self.name:
    #         self.name = f"{str(self.owner.first_name)}\'s Organization"
    #     super().save(*args, **kwargs)

    def clean(self):

        if self.subdomain.lower() in ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']:
            raise ValidationError({"subdomain": "Reserved organization not allowed."})

    def save(self, *args, **kwargs):
        if not self.model_status:
            self.model_status = {
                "10": "not_requested",
                "11": "not_requested",
                "12": "not_requested",
                "13": "not_requested",
                "20": "disabled",
                "21": "enabled",
                "30": "not_requested",
                "40": "not_requested",
                "41": "not_requested",
                "42": "not_requested",
                "43": "not_requested",
            }

        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


# Create your models here.
class Profile(models.Model):

    user = models.OneToOneField(User, on_delete=models.CASCADE, default=None, unique=True)
    updated_at = models.DateTimeField(auto_now_add=True)
    address = models.CharField(
        max_length=200,
        blank=True,
        null=True,
    )
    billing_address = models.TextField(null=True, blank=True)  # billing address comes from payment gateway.
    profile_image_url = models.CharField(max_length=1000, null=True, blank=True)
    # subscription = models.ForeignKey(
    #     PlansAndFeature, on_delete=models.DO_NOTHING, blank=True, null=True
    # )
    created_organization = models.OneToOneField(Organization, null=True, blank=True, on_delete=models.SET_NULL)
    no_of_queries = models.TextField(default=0)
    no_of_content = models.TextField(default=0)
    no_of_projects = models.CharField(max_length=100, null=False, default=0)
    no_of_conversations = models.IntegerField(default=0)
    free_plan_used = models.BooleanField(default=False)
    plan_expiry_at = models.DateTimeField(null=True, blank=True)
    plan_created_at = models.DateTimeField(auto_now_add=True)
    is_plan_expired = models.BooleanField(default=False)
    is_canceled_monthly_pay = models.BooleanField(default=False)
    is_query_limit_expired = models.BooleanField(default=False)
    is_changing_plan = models.BooleanField(default=False)
    is_account_deleted = models.BooleanField(default=False)
    can_share_chat = models.BooleanField(default=False)
    is_active = models.BooleanField(default=False)
    is_end_user = models.BooleanField(default=False)
    last_selected_organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name='last_selected_by_users')

    # def save(self, *args, **kwargs):
    #     if not self.subscription:
    #         self.free_plan_used = True
    #         self.subscription_id = 1  # for free plan
    #         self.plan_created_at = datetime.now()
    #         self.plan_expiry_at = datetime.now() + timedelta(days=31)
    #     super().save(*args, **kwargs)
    # def is_plan_expired(self):
    #     return self.plan_expiry_at < timezone.now()

    def __str__(self):
        return str(self.user.email)


class OrganizationMember(models.Model):
    OWNER = 'owner'
    ADMIN = 'admin'
    USER = 'user'
    END_USER = 'end_user'

    ROLES = [
        (OWNER, 'Owner'),
        (ADMIN, 'Admin'),
        (USER, 'User'),
        (END_USER, 'End User'),
    ]
    organization = models.ForeignKey(Organization, related_name='organizations_name', on_delete=models.CASCADE)
    user = models.ForeignKey(Profile, related_name='organization_members', on_delete=models.CASCADE, null=True)
    email = models.EmailField(null=False)
    name = models.CharField(max_length=255, blank=True, null=True)
    role = models.CharField(max_length=255, choices=ROLES)
    added_to_organization = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # is_deleted = models.BooleanField(default=False)
    invitation_accepted = models.BooleanField(default=False)

    class Meta:
        unique_together = ('organization', 'email')

    def save(self, *args, **kwargs):
        if not self.email and self.user:
            self.email = self.user.user.email
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.id)


class InvitationToken(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    inviter = models.ForeignKey(User, related_name='sent_invitations', on_delete=models.CASCADE)
    organization_member_id = models.IntegerField(null=True)
    project_member_id = models.IntegerField(null=True)
    invitee_email = models.EmailField(null=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                check=(models.Q(organization_member_id__isnull=False) | models.Q(project_member_id__isnull=False)),
                name='atleast_one_member_id_should_be_present',
            )
        ]

    def __str__(self):
        return f'Invitation from {self.inviter} to {self.invitee_email} for'


class ModelDetails(models.Model):
    name = models.CharField(max_length=100, unique=False)
    provider = models.CharField(max_length=100)
    api_key = models.CharField(max_length=500, blank=True)
    endpoint = models.CharField(max_length=500, blank=True)
    model = models.CharField(max_length=50)
    api_version = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return str(self.name)


class EmbeddingModelDetails(models.Model):
    provider = models.CharField(max_length=100)
    api_key = models.CharField(max_length=500, blank=True)
    endpoint = models.CharField(max_length=500, blank=True)
    model = models.CharField(max_length=50)
    api_version = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return str(self.provider)


class OrganizationEventLog(models.Model):
    ADDED = 'added'
    CREATED = 'created'
    DELETED = 'deleted'
    UPDATED = 'updated'

    EVENT_CHOICES = [
        (CREATED, 'created'),
        (ADDED, 'added'),
        (DELETED, 'deleted'),
        (UPDATED, 'updated'),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True)
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES)
    message = models.TextField()
    created_at = models.DateTimeField()
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    updated_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.message


class FeatureAccess(models.Model):
    plan_name = models.ForeignKey(PlansAndFeature, on_delete=models.DO_NOTHING, blank=True, null=True)
    profile_user = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name='subscription', null=True, blank=True)
    allowed_no_of_projects = models.IntegerField(default=1)
    allowed_no_of_content = models.IntegerField(default=1000000)
    allowed_no_of_queries = models.IntegerField(default=100)
    allowed_no_of_suburls = models.IntegerField(default=0)
    allowed_no_of_conversations = models.IntegerField(default=10)
    allowed_no_of_members = models.IntegerField(default=1)
    plan_data_message = models.JSONField(default=list, null=True)
    sub_text = models.CharField(max_length=100, null=True)
    price = models.CharField(max_length=100, null=True)
    is_call_support_enabled = models.BooleanField(default=False)
    can_change_branding = models.BooleanField(default=False)
    can_show_attachments = models.BooleanField(default=False)
    can_memorize = models.BooleanField(default=False)
    can_get_response_from_gpt = models.BooleanField(default=False)
    can_learn_info = models.BooleanField(default=False)
    can_access_url = models.BooleanField(default=False)
    can_access_files = models.BooleanField(default=False)
    can_access_sitemap = models.BooleanField(default=False)
    can_access_confluence = models.BooleanField(default=False)
    can_access_amazon_s3 = models.BooleanField(default=False)
    can_access_google_drive = models.BooleanField(default=False)
    can_access_one_drive = models.BooleanField(default=False)
    can_access_recrawling = models.BooleanField(default=False)
    can_access_support_agent = models.BooleanField(default=False)
    can_access_sales_assistant = models.BooleanField(default=False)
    can_access_onboarding_guide = models.BooleanField(default=False)
    can_access_learning_coach_tutor = models.BooleanField(default=False)
    can_access_hr_assistant = models.BooleanField(default=False)
    can_access_receptionist_front_desk_agent = models.BooleanField(default=False)
    can_access_event_assistant = models.BooleanField(default=False)
    can_access_product_expert = models.BooleanField(default=False)
    can_access_feedback_collector = models.BooleanField(default=False)
    can_access_custom_persona = models.BooleanField(default=False)
    can_access_shared_link = models.BooleanField(default=False)
    can_access_conversation_plateform = models.BooleanField(default=False)
    can_access_website = models.BooleanField(default=False)
    can_access_mobile_app = models.BooleanField(default=False)
    can_access_ms_team = models.BooleanField(default=False)
    can_access_slack = models.BooleanField(default=False)
    can_access_openai = models.BooleanField(default=False)
    can_access_azure = models.BooleanField(default=False)
    can_access_bedrock = models.BooleanField(default=False)
    can_access_anthropic = models.BooleanField(default=False)
    can_access_conversation = models.BooleanField(default=False)
    can_access_voice_input = models.BooleanField(default=False)
    can_access_image_video = models.BooleanField(default=False)
    can_access_sound_notification = models.BooleanField(default=False)
    can_access_lead_generation = models.BooleanField(default=False)
    can_access_citation = models.BooleanField(default=False)
    can_access_branding = models.BooleanField(default=False)
    can_access_logs = models.BooleanField(default=False)
    can_access_support_desk = models.BooleanField(default=False)
    can_access_help = models.BooleanField(default=False)
    # accessible_super_agents = models.JSONField(default=list, blank=True)  # List of super agent IDs accessible to this user

    def __str__(self):
        return f"{self.profile_user} - {self.plan_name.name}"

    # def save(self, *args, **kwargs):
    #     if self.plan_name and self.plan_name.name.lower() != 'enterprise':
    #         self.set_defaults_based_on_plan(self.plan_name.name.lower())
    #     super().save(*args, **kwargs)

    # def set_defaults_based_on_plan(self, plan_name):

    #     if plan_name in PLAN_DEFAULTS:
    #         for field, value in PLAN_DEFAULTS[plan_name].items():
    #             setattr(self, field, value)

    def save(self, *args, **kwargs):
        try:
            if self.plan_name:
                pf_instance = self.plan_name
                if pf_instance.name.lower() not in ["custom"]:
                    for field in self._meta.get_fields():
                        if field.concrete and not field.many_to_many and field.name not in ['id', 'plan_name', 'profile_user'] and hasattr(pf_instance, field.name):
                            setattr(self, field.name, getattr(pf_instance, field.name))
        except Exception as e:
            print(f"Error setting defaults based on plan: {e}")
            # Maintain the original functionality for current plans
        super().save(*args, **kwargs)


class MicrosoftAppConfigSSO(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    tenant_id = models.CharField(max_length=100)
    application_id = models.CharField(max_length=255)
    application_secret = models.CharField(max_length=255)
    redirect_uri = models.URLField()
    is_sso_enabled = models.BooleanField(default=False)
    require_sso_login = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Microsoft SSO Configuration"
        verbose_name_plural = "Microsoft SSO Configurations"

    def __str__(self):
        return f"Microsoft App: {self.application_id}"


class MicrosoftAppConfigSSOUser(models.Model):
    tenant = models.ForeignKey(MicrosoftAppConfigSSO, on_delete=models.CASCADE, verbose_name="Microsoft SSO Configuration")  # Delete all SSO users if tenant config is deleted
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="microsoft_sso_user")  # Delete user if SSO entry deleted (or vice versa)
    oid = models.CharField(max_length=100, unique=True)
    email = models.EmailField()
    name = models.CharField(max_length=255)
    profile_image_url = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        verbose_name = "Microsoft SSO User"
        verbose_name_plural = "Microsoft SSO Users"

    def __str__(self):
        return f"{self.name} ({self.email})"


class CaptchaConfig(models.Model):
    organization = models.OneToOneField(Organization, on_delete=models.CASCADE, related_name='captcha_config')
    is_captcha_enabled = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.organization.name} - Captcha {'Enabled' if self.is_captcha_enabled else 'Disabled'}"
