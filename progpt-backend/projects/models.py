import os
import uuid

from django.db import models
from django.utils import timezone
from datetime import timedelta

from django.contrib.auth.models import User
from accounts.models import Organization, Profile, ModelDetails
from django.conf import settings
from cryptography.fernet import Fernet
import base64


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True, db_index=True)

    def save(self, *args, **kwargs):
        self.name = self.name.lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']


class Project(models.Model):
    id = models.UUIDField(primary_key=True, editable=False, default=uuid.uuid4)
    name = models.CharField(max_length=250)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True)
    chroma_db_path = models.CharField(max_length=500, blank=True)
    data_retention = models.TextField(default='keep', blank=True)
    is_public = models.BooleanField(default=True, help_text='Public for End user Platform')
    # organization = models.OneToOneField(Organization, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_sa_agent = models.BooleanField(default=False, help_text="Is a Super Admin–managed agent/project")
    is_active = models.BooleanField(default=True)
    marketplace_public = models.BooleanField(default=False, help_text="If True, visible to all in marketplace. If False, restricted by allowed_plans/allowed_organizations")

    allowed_plans = models.ManyToManyField('accounts.PlansAndFeature', blank=True, related_name='allowed_sa_agents')
    allowed_organizations = models.ManyToManyField('accounts.Organization', blank=True, related_name='special_sa_agents')
    tags = models.ManyToManyField(Tag, related_name='projects', blank=True)
    rating = models.DecimalField(max_digits=2, decimal_places=1, default=0.0, help_text='Agent rating (0.0 to 5.0)')

    # def save(self, *args, **kwargs):
    #     if not self.organization and self.user and self.user.is_active:
    #         self.organization = self.user.profile.created_organization
    #     super().save(*args, **kwargs)

    def __str__(self):
        return str(self.id)


class ProjectSetting(models.Model):

    class PersonaCategory(models.TextChoices):
        SUPPORT_AGENT = 'support_agent', 'Support Agent'
        SALES_ASSISTANT = 'sales_assistant', 'Sales Assistant'
        ONBOARDING_GUIDE = 'onboarding_guide', 'Onboarding Guide'
        LEARNING_COACH = 'learning_coach', 'Learning Coach/Tutor'
        HR_ASSISTANT = 'hr_assistant', 'HR Assistant'
        RECEPTIONIST = 'receptionist', 'Receptionist/Front Desk Agent'
        EVENT_ASSISTENT = 'event_assistant', 'Event Assistant'
        PRODUCT_EXPERT = 'product_expert', 'Product Expert'
        FEEDBACK_COLLECTOR = 'feedback_collector', 'Feedback Collector'
        CUSTOM = 'custom', 'Custom Persona'

    UserInitiated = 'user-initiated'
    AlwaysShow = 'always-show'
    AlwaysHide = 'always-hide'

    CITATION_SHOW_TYPE = [
        (UserInitiated, 'user-initiated'),
        (AlwaysShow, 'always-show'),
        (AlwaysHide, 'always-hide'),
    ]

    project = models.OneToOneField(Project, on_delete=models.CASCADE)
    # [FIXME]: this is a location address, please do not change to url field until we migrate to S3.
    logo_image_url = models.CharField(max_length=1000, null=True)
    background_image_url = models.CharField(max_length=1000, null=True)
    theme_color = models.CharField(max_length=100, null=True)
    custom_persona = models.TextField(blank=True, null=True)
    chatbot_ending_msg = models.CharField(max_length=1000, null=True)
    custom_prompt = models.CharField(max_length=1000, null=True, default='Send a message')
    is_progpt_branding_enabled = models.BooleanField(default=False, null=True)
    is_citation_show_enabled = models.BooleanField(default=False, null=True)
    citation_view_type = models.CharField(max_length=200, choices=CITATION_SHOW_TYPE, default=AlwaysHide)
    is_sharing_enabled = models.BooleanField(default=False)
    is_embedded_enabled = models.BooleanField(default=False)
    is_memorization_enabled = models.BooleanField(default=False)
    is_gpt_response_enabled = models.BooleanField(default=False)
    is_sound_enabled = models.BooleanField(default=False)

    chatbot_dimension_data = models.JSONField(default=list, null=True)
    text_colour = models.CharField(max_length=100, null=True, default='#00000099')
    launcher_icon = models.CharField(max_length=1000, null=True)
    persona_title = models.CharField(max_length=1000, default='Ask me anything!')

    combined_model_id = models.IntegerField(default=21)  # Model for generating embedding and QA
    qa_model_id = models.IntegerField(default=21)  # model for only QA
    text_colour = models.CharField(max_length=100, null=True, default='#00000099')
    header_color = models.CharField(max_length=100, null=True, default='#45026C')
    header_text_color = models.CharField(max_length=100, null=True, default='white')
    is_collecting_leads = models.BooleanField(default=False)
    is_voice_input_enabled = models.BooleanField(default=False)
    is_image_video_response_enabled = models.BooleanField(default=False)

    content_count = models.IntegerField(default=0)

    embedded_website = models.JSONField(default=list, null=True)
    custom_persona_type = models.CharField(max_length=100, choices=PersonaCategory.choices, default=PersonaCategory.CUSTOM, null=True, blank=True)

    mobile_bot_enabled = models.BooleanField(default=False)
    is_conversation_plateform_enabled = models.BooleanField(default=False)

    embed_app_name = models.JSONField(default=list, null=True)

    mobile_bot_dimension = models.JSONField(default=list, null=True)
    custom_greeting_message = models.CharField(max_length=1000, null=True, default='Hey! How can I assist you today?')
    is_custom_greeting_message_enabled = models.BooleanField(default=True)
    sub_domain = models.JSONField(default=list, null=True)

    is_context_prompt_enabled = models.BooleanField(default=False)
    context_prompt = models.JSONField(null=True, blank=True)

    def __str__(self):
        return self.project.__str__()

    @property
    def is_slack_integrated(self):
        return ApiKey.objects.filter(project=self.project, api_type=ApiKey.SLACK).exists()

    @property
    def is_team_integrated(self):
        return ChatBotConfiguration.objects.filter(project=self.project).exists()


class DataSource(models.Model):
    Confluence = 'confluence'
    Uploads = 'uploads'
    WebURL = 'webUrl'
    Database = 'database'
    SiteMap = 'sitemap'
    AWS_S3 = 'aws_s3'
    OneDrive = 'onedrive'
    GoogleDrive = 'google_drive'
    File_Attachment = 'file_attachment'

    MEDIA_TYPE = [(Confluence, 'confluence'), (Uploads, 'uploads'), (WebURL, 'webUrl'), (Database, 'database'), (SiteMap, 'sitemap'), (AWS_S3, 'aws_s3'), (OneDrive, 'onedrive'), (GoogleDrive, 'google_drive'), (File_Attachment, 'file_attachment')]
    OK = 'ok'
    PENDING = 'pending'
    ERROR = 'error'
    IN_PROGRESS = 'in-progress'
    READY = 'ready'
    EVENT_CHOICES = [(OK, 'ok'), (PENDING, 'pending'), (IN_PROGRESS, 'in-progress'), (ERROR, 'error'), (READY, 'ready')]
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=True)
    # [FIXME]: this is a location address, please do not change to url field until we migrate to S3.
    data_url = models.CharField(max_length=5000)
    name = models.CharField(max_length=5000)
    type = models.CharField(max_length=50, choices=MEDIA_TYPE)
    crawled_status = models.CharField(max_length=100, default='ok', choices=EVENT_CHOICES)
    index_status = models.CharField(max_length=100, default='pending', choices=EVENT_CHOICES)
    confluence_username = models.EmailField(null=True, blank=True)
    confluence_api_key = models.CharField(max_length=500, blank=True)
    is_fetch_attachments_enabled = models.BooleanField(default=False)
    # When a particular project is deleted, the is_project_deleted function will be true, so that
    # when the cron runs, these files will be deleted from the server.
    # deleted_at = models.DateTimeField(null=True)
    is_deleted = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True)
    # New fields for database credentials
    db_username = models.CharField(max_length=255, null=True, blank=True)
    db_password = models.CharField(max_length=255, null=True, blank=True)
    db_host = models.CharField(max_length=255, null=True, blank=True)
    db_port = models.IntegerField(null=True, blank=True)
    db_type = models.CharField(max_length=255, null=True, blank=True)

    times_crawled = models.IntegerField(default=1 if crawled_status == OK else 0)
    crawl_start_time = models.DateTimeField(auto_now_add=True, null=True)
    crawl_end_time = models.DateTimeField(auto_now=True, null=True)
    auto_crawl_time = models.CharField(max_length=50, null=True, blank=True)
    is_update_auto_crawl = models.BooleanField(default=False)

    # Foreign key to link data source to bucket data
    bucket_data = models.ForeignKey('BucketData', on_delete=models.SET_NULL, null=True, blank=True, related_name='bucket_data_sources')

    error_message = models.TextField(blank=True, default='')
    summary = models.TextField(blank=True, default='')

    def __str__(self):
        return self.name

    def _data_url(self):
        return self.name if self.type == self.Uploads else self.data_url

    @property
    def crawl_duration(self):
        if self.crawl_start_time and self.crawl_end_time:
            duration = self.crawl_end_time - self.crawl_start_time
            return max(duration, timedelta(0))
        return timedelta(0)

    # def delete(self, *args, **kwargs):
    #     try:
    #         if self.project:
    #             if self.type == DataSource.Uploads:
    #                 file_path = self.data_url
    #                 delete_embeddings(file_path, str(self.project))

    #                 if os.path.exists(file_path):
    #                     os.remove(file_path)
    #                     print({'message': 'In datasource delete override File deleted successfully.'})
    #                 else:
    #                     print({'detail': 'File not found.'})

    #             elif self.type == DataSource.Confluence:
    #                 to_delete = f'{self.data_url}/spaces/{self.name}'
    #                 delete_confluence_embeddings(to_delete, str(self.project), str(self.project), self.id)

    #             elif self.type == DataSource.WebURL:
    #                 delete_urls_embeddings(self.data_url, str(self.project), str(self.project))

    #         # if need add entry in Event logs but insure duplicate
    #         super().delete(*args, **kwargs)

    #     except Exception as e:
    #         print({'detail': f' In datasource delete override Error in delete operation: {str(e)}'})
    #         raise Exception(f'In datasource delete override Error in delete operation: {str(e)}')


class EventLog(models.Model):
    CRAWLED = 'crawled'
    RECRAWLED = 'recrawled'
    CREATED = 'created'
    DELETED = 'deleted'
    INTEGRATED = 'integrated'
    UPDATED = 'updated'
    RENAMED = 'renamed'
    SETTINGS = 'settings'
    ERROR = 'error'
    USER_ADDED = 'user-added'
    ADDED = 'added'
    EXPORT = 'exported'

    EVENT_CHOICES = [
        (CRAWLED, 'crawled'),
        (RECRAWLED, 'recrawled'),
        (CREATED, 'created'),
        (DELETED, 'deleted'),
        (DELETED, 'uploaded'),
        (INTEGRATED, 'integrated'),
        (RENAMED, 'renamed'),
        (SETTINGS, 'settings'),
        (ERROR, 'error'),
        (USER_ADDED, 'user-added'),
        (ADDED, 'added'),
        (EXPORT, 'exported'),
    ]
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True)
    data_source = models.ForeignKey(DataSource, on_delete=models.SET_NULL, null=True)
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES)
    message = models.TextField()
    created_at = models.DateTimeField()
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    updated_at = models.DateTimeField(default=timezone.now)

    def save(self, *args, **kwargs):
        if not self.message:
            data_source_name = self.data_source.name if self.data_source else 'Unknown source'
            project_name = self.project.name
            default_message = ''
            if self.event_type == self.CREATED:
                if self.data_source.type == DataSource.Uploads:
                    default_message = f'{data_source_name} was uploaded'
                elif self.data_source.type == DataSource.WebURL:
                    default_message = f'{data_source_name} is integrated'
                elif self.data_source.type == DataSource.Confluence:
                    default_message = f'Confluence with URL {data_source_name} was integrated'
                elif self.data_source.type == DataSource.SiteMap:
                    default_message = f'Sitemap {data_source_name} is integrated'
            elif self.event_type == self.DELETED:
                default_message = f'{data_source_name} was deleted from project {project_name}'
            elif self.event_type == self.CRAWLED:
                default_message = f'{data_source_name} was crawled from project {project_name}'
            elif self.event_type == self.RECRAWLED:
                default_message = f'{data_source_name} was re-crawled from project {project_name}'
            elif self.event_type == self.SETTINGS:
                default_message = f'{project_name} Agent settings were updated'
            elif self.event_type == self.RENAMED:
                default_message = f'Agent {project_name} was Re-named'
            else:
                default_message = f'{data_source_name} is {self.event_type}'

            self.message = default_message
        super(EventLog, self).save(*args, **kwargs)

    def __str__(self):
        return self.message


class ProjectMember(models.Model):
    ORG_OWNER = 'organization owner'
    ORG_ADMIN = 'organization admin'
    PROJECT_ADMIN = 'agent admin'
    PROJECT_USER = 'agent user'
    END_USER = 'end_user'

    ROLES = [
        (ORG_OWNER, 'Organization Owner'),
        (ORG_ADMIN, 'Organization Admin'),
        (PROJECT_ADMIN, 'Agent Admin'),
        (PROJECT_USER, 'Agent User'),
        (END_USER, 'End User'),
    ]
    project = models.ForeignKey(Project, related_name='project', on_delete=models.CASCADE)
    user = models.ForeignKey(Profile, related_name='project_member', on_delete=models.CASCADE, null=True)
    organization = models.ForeignKey(Organization, related_name='projects_organization', on_delete=models.CASCADE)
    name = models.CharField(max_length=255, blank=True, null=True)
    email = models.EmailField(null=False)
    role = models.CharField(max_length=255, choices=ROLES)
    invitation_accepted = models.BooleanField(default=False)
    assigned_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.email and self.user:
            self.email = self.user.user.email
        super().save(*args, **kwargs)

    class Meta:
        unique_together = ('project', 'email')

    def __str__(self):
        return str(self.id)


class DatabaseMetadata(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE)  # Foreign key to Project model
    metadata = models.JSONField()  # Store database metadata as a JSON object
    created_at = models.DateTimeField(auto_now_add=True)  # Auto-generate timestamp when created
    updated_at = models.DateTimeField(auto_now=True)  # Auto-update timestamp on modification

    def __str__(self):
        return f'Metadata for Project {self.project_id}'


class ChatBotConfiguration(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application_id = models.CharField(max_length=255)
    application_secret = models.CharField(max_length=255)
    tenant_id = models.CharField(max_length=255)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=True)
    type = models.CharField(max_length=255, null=True, blank=True)
    url = models.CharField(max_length=255, null=True, blank=True)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Update URL if not already set
        if not self.url and self.project and self.id:
            self.url = f"{settings.BASE_URL}/projects/bot/{self.id}/"
            super().save(update_fields=['url'])

    def __str__(self):
        return str(self.application_id)


class DataChunkProcess(models.Model):
    OK = 'ok'
    CRAWLED = 'crawled'
    PENDING = 'pending'
    ERROR = 'error'
    IN_PROGRESS = 'in-progress'
    SKIPPED = 'skipped'
    READY = 'ready'
    EVENT_CHOICES = [
        (PENDING, 'pending'),
        (IN_PROGRESS, 'in-progress'),
        (CRAWLED, 'crawled'),
        (READY, 'ready'),
        (SKIPPED, 'skipped'),
        (OK, 'ok'),
        (ERROR, 'error'),
    ]
    STATUS_200_OK = '200'
    STATUS_404_NOT_FOUND = '404'
    STATUS_CHOICES = [
        (STATUS_200_OK, '200'),
        (STATUS_404_NOT_FOUND, '404'),
    ]
    name = models.CharField(max_length=500, default='')
    data_source = models.ForeignKey(DataSource, on_delete=models.CASCADE)
    confluence_config = models.JSONField(default=dict, blank=True, null=True)
    chunk_index = models.IntegerField(null=True, default=None)
    start_page = models.IntegerField(null=True, default=None)
    data_url = models.URLField(default='', max_length=5000)
    end_page = models.IntegerField(null=True, default=None)
    status = models.CharField(max_length=20, default=PENDING, choices=EVENT_CHOICES)
    result_data = models.JSONField(default=list)
    website_response_status = models.CharField(max_length=5, default=STATUS_200_OK)
    website_html_response = models.TextField(default='')
    error = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sub_urls = models.JSONField(blank=True, null=True)

    class Meta:
        unique_together = ('name', 'data_url', 'data_source')


class SlackIntegration(models.Model):
    organization_id = models.CharField(max_length=255, null=True, blank=True)
    agent_id = models.CharField(max_length=255, null=True, blank=True)
    workspace_id = models.CharField(max_length=255)
    slack_access_token = models.TextField()
    bot_user_id = models.CharField(max_length=255, null=True, blank=True)
    team_name = models.CharField(max_length=255, null=True, blank=True)
    active_agent_id = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def encrypt(self, raw_text):
        cipher = Fernet(settings.ENCRYPTION_KEY)
        return base64.urlsafe_b64encode(cipher.encrypt(raw_text.encode())).decode()

    def decrypt(self, enc_text):
        cipher = Fernet(settings.ENCRYPTION_KEY)
        return cipher.decrypt(base64.urlsafe_b64decode(enc_text)).decode()

    @property
    def slack_token(self):
        return self.decrypt(self.slack_access_token) if self.slack_access_token else None

    @slack_token.setter
    def slack_token(self, value):
        self.slack_access_token = self.encrypt(value) if value else None

    def __str__(self):
        return f"Workspace {self.team_name} ({self.workspace_id})"


class ApiKey(models.Model):
    SLACK = "slack"
    SHARE_CHAT = "share_chat"
    API_TYPE_CHOICES = [
        (SLACK, 'slack'),
        (SHARE_CHAT, 'share_chat'),
    ]
    name = models.CharField(max_length=100, help_text="A descriptive name for this API key")
    key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='api_key')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, null=True)
    api_type = models.CharField(max_length=20, default=SLACK, choices=API_TYPE_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} (Project: {self.project.name})"

    class Meta:
        verbose_name = "API Key"
        verbose_name_plural = "API Keys"
        ordering = ['-created_at']


class MicrosoftToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    user_email = models.EmailField(blank=True, null=True)
    access_token = models.TextField()
    refresh_token = models.TextField()
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    project_id = models.ForeignKey(Project, on_delete=models.CASCADE, null=True, blank=True)
    temp_project_id = models.CharField(max_length=36, null=True, blank=True)

    class Meta:
        verbose_name = "Microsoft OneDrive Token"
        verbose_name_plural = "Microsoft OneDrive Tokens"
        ordering = ['-created_at']


class GoogleDriveToken(models.Model):
    user_id = models.ForeignKey(User, on_delete=models.CASCADE)
    access_token = models.TextField()
    user_email = models.TextField()
    refresh_token = models.TextField()
    expires_at = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    project_id = models.ForeignKey(Project, on_delete=models.CASCADE, null=True, blank=True)
    temp_project_id = models.CharField(max_length=36, null=True, blank=True)

    class Meta:
        verbose_name = "Google Drive Token"
        verbose_name_plural = "Google Drive Tokens"
        ordering = ['-created_at']


class UserFavoriteProject(models.Model):
    user = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='favorite_projects')
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'project', 'organization')

    def __str__(self):
        return f"{self.user.user.email} - {self.project.name}"


class BucketData(models.Model):
    """
    Model to store S3 bucket information and manage relationships with data sources.
    """

    id = models.UUIDField(primary_key=True, editable=False, default=uuid.uuid4)
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    bucket_name = models.CharField(max_length=255)
    aws_access_key_id = models.CharField(max_length=256)
    aws_secret_access_key = models.CharField(max_length=256)
    aws_region = models.CharField(max_length=100, default='ap-south-1')
    prefix_list = models.JSONField(default=list, blank=True)  # Store prefix configurations
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('project', 'bucket_name', 'aws_region')
        verbose_name = "S3 Bucket Data"
        verbose_name_plural = "S3 Bucket Data"

    def __str__(self):
        return f"{self.bucket_name} ({self.project.name})"

    @property
    def total_data_sources(self):
        """Return count of associated data sources"""
        return self.bucket_data_sources.filter(is_deleted=False).count()


class McpProvider(models.Model):
    """Model to store MCP (Model Context Protocol) server configurations"""

    name = models.CharField(max_length=255, help_text="A unique name for the MCP server")
    protocol = models.CharField(max_length=20, choices=[('stdio', 'StdIO'), ('http', 'HTTP'), ('sse', 'SSE')], default='http', help_text="The type of the MCP provider.")
    is_active = models.BooleanField(default=False, help_text="Whether the server is active")
    host = models.CharField(max_length=255, help_text="Server host/IP address")
    port = models.IntegerField(help_text="Server port number")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "MCP Provider"
        verbose_name_plural = "MCP Providers"
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class ProjectMcpBinding(models.Model):
    """Model to link MCP servers to projects"""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='mcp_bindings')
    mcp_provider = models.ForeignKey(McpProvider, on_delete=models.CASCADE, related_name='project_bindings')

    is_enabled = models.BooleanField(default=False, help_text="Whether this MCP server is enabled for this project")
    credentials = models.JSONField(default=dict, help_text="Store client_id, client_secret and code")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Project MCP Binding"
        verbose_name_plural = "Project MCP Bindings"
        unique_together = ('project', 'mcp_provider')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.project.name} - {self.mcp_provider.name}"
