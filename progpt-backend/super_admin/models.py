from django.db import models
from accounts.models import Profile

# Create your models here.


class Ticket(models.Model):

    class ContactType(models.TextChoices):
        MESSAGE = 'message', 'Message'
        CALL = 'call', 'Call'
        PLAN_REQUEST = 'plan_request', 'Plan Request'
        AGENT_REQUEST = 'agent_request', 'Agent Request'
        CONTACT_FORM = 'contact_form', 'Contact Form'

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, null=True, blank=True)
    contact_type = models.CharField(max_length=500, choices=ContactType.choices, default=ContactType.MESSAGE)
    title = models.CharField(max_length=200, null=True, blank=True)
    description = models.TextField()
    plan_name = models.CharField(max_length=100, null=True, blank=True)
    image_urls = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'super_admin'

    def __str__(self):
        return self.title


class SuperAgentCustomization(models.Model):

    alias_name = models.CharField(max_length=100)
    logo_image_url = models.CharField(max_length=1000, null=True)
    background_image_url = models.CharField(max_length=1000, null=True)
    theme_color = models.CharField(max_length=100, null=True)
    is_sharing_enabled = models.BooleanField(default=False)
    is_embedded_enabled = models.BooleanField(default=False)
    is_sound_enabled = models.BooleanField(default=False)
    chatbot_dimension_data = models.JSONField(default=list, null=True)
    text_colour = models.CharField(max_length=100, null=True, default='#00000099')
    launcher_icon = models.CharField(max_length=1000, null=True)
    persona_title = models.CharField(max_length=1000, default='Ask me anything!')
    header_color = models.CharField(max_length=100, null=True, default='#45026C')
    header_text_color = models.CharField(max_length=100, null=True, default='white')
    is_collecting_leads = models.BooleanField(default=False)
    is_voice_input_enabled = models.BooleanField(default=False)
    is_image_video_response_enabled = models.BooleanField(default=False)
    embedded_website = models.JSONField(default=list, null=True)
    mobile_embed_config = models.JSONField(default=dict, null=True, blank=True)
    mobile_bot_enabled = models.BooleanField(default=False)
    is_conversation_plateform_enabled = models.BooleanField(default=False)
    embed_app_name = models.JSONField(default=list, null=True)
    mobile_bot_dimension = models.JSONField(default=list, null=True)
    sub_domain = models.JSONField(default=list, null=True)
    custom_greeting_message = models.CharField(max_length=1000, null=True, default='Hey! How can I assist you today?')
    is_context_prompt_enabled = models.BooleanField(default=False)
    context_prompt = models.JSONField(null=True, blank=True)
    chatbot_ending_msg = models.CharField(max_length=1000, null=True)
    custom_prompt = models.CharField(max_length=1000, null=True, default='Send a message')


class SuperAgentMap(models.Model):
    agent = models.ForeignKey('projects.Project', on_delete=models.CASCADE)
    assigned_orgs = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE)
    custom_settings = models.ForeignKey(SuperAgentCustomization, on_delete=models.SET_NULL, null=True, blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('agent', 'assigned_orgs')
        verbose_name = 'Super Agent Mapping'
        verbose_name_plural = 'Super Agent Mappings'

    def __str__(self):
        agent_name = getattr(self.agent, 'name', 'Unknown Agent') if self.agent else 'Unknown Agent'
        org_name = getattr(self.assigned_orgs, 'name', 'Unknown Organization') if self.assigned_orgs else 'Unknown Organization'
        return f"{agent_name} -> {org_name}"
