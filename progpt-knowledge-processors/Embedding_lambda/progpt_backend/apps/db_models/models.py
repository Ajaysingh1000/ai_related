# This is an auto-generated Django model module.
# You'll have to do the following manually to clean this up:
#   * Rearrange models' order
#   * Make sure each model has one field with primary_key=True
#   * Make sure each ForeignKey and OneToOneField has `on_delete` set to the desired behavior
#   * Remove `managed = False` lines if you wish to allow Django to create, modify, and delete the table
# Feel free to rename the models, but don't rename db_table values or field names.
from django.db import models


class AccountsEmbeddingmodeldetails(models.Model):
    id = models.BigAutoField(primary_key=True)
    provider = models.CharField(max_length=100)
    api_key = models.CharField(max_length=500)
    endpoint = models.CharField(max_length=500)
    model = models.CharField(max_length=50)
    api_version = models.CharField(max_length=50)

    class Meta:
        managed = False
        db_table = 'accounts_embeddingmodeldetails'


class AccountsFeatureaccess(models.Model):
    id = models.BigAutoField(primary_key=True)
    allowed_no_of_projects = models.IntegerField()
    allowed_no_of_content = models.IntegerField()
    allowed_no_of_queries = models.IntegerField()
    allowed_no_of_suburls = models.IntegerField()
    allowed_no_of_conversations = models.IntegerField()
    allowed_no_of_members = models.IntegerField()
    plan_data_message = models.JSONField(blank=True, null=True)
    sub_text = models.CharField(max_length=100, blank=True, null=True)
    price = models.CharField(max_length=100, blank=True, null=True)
    is_call_support_enabled = models.BooleanField()
    can_change_branding = models.BooleanField()
    can_show_attachments = models.BooleanField()
    can_memorize = models.BooleanField()
    can_get_response_from_gpt = models.BooleanField()
    can_learn_info = models.BooleanField()
    can_access_sitemap = models.BooleanField()
    can_access_confluence = models.BooleanField()
    can_access_amazon_s3 = models.BooleanField()
    can_access_google_drive = models.BooleanField()
    can_access_one_drive = models.BooleanField()
    can_access_recrawling = models.BooleanField()
    can_access_support_agent = models.BooleanField()
    can_access_sales_assistant = models.BooleanField()
    can_access_onboarding_guide = models.BooleanField()
    can_access_learning_coach_tutor = models.BooleanField()
    can_access_hr_assistant = models.BooleanField()
    can_access_receptionist_front_desk_agent = models.BooleanField()
    can_access_event_assistant = models.BooleanField()
    can_access_product_expert = models.BooleanField()
    can_access_feedback_collector = models.BooleanField()
    can_access_custom_persona = models.BooleanField()
    can_access_shared_link = models.BooleanField()
    can_access_website = models.BooleanField()
    can_access_mobile_app = models.BooleanField()
    can_access_ms_team = models.BooleanField()
    can_access_slack = models.BooleanField()
    can_access_openai = models.BooleanField()
    can_access_azure = models.BooleanField()
    can_access_bedrock = models.BooleanField()
    can_access_anthropic = models.BooleanField()
    can_access_conversation = models.BooleanField()
    can_access_voice_input = models.BooleanField()
    can_access_sound_notification = models.BooleanField()
    can_access_lead_generation = models.BooleanField()
    can_access_citation = models.BooleanField()
    can_access_branding = models.BooleanField()
    can_access_logs = models.BooleanField()
    can_access_support_desk = models.BooleanField()
    can_access_help = models.BooleanField()
    plan_name = models.ForeignKey('AccountsPlansandfeature', models.DO_NOTHING, blank=True, null=True)
    profile_user = models.OneToOneField('AccountsProfile', models.DO_NOTHING, blank=True, null=True)
    can_access_files = models.BooleanField()
    can_access_url = models.BooleanField()

    class Meta:
        managed = False
        db_table = 'accounts_featureaccess'


class AccountsInvitationtoken(models.Model):
    id = models.UUIDField(primary_key=True)
    organization_member_id = models.IntegerField(blank=True, null=True)
    project_member_id = models.IntegerField(blank=True, null=True)
    invitee_email = models.CharField(max_length=254)
    created_at = models.DateTimeField(auto_now_add=True)
    inviter = models.ForeignKey('AuthUser', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'accounts_invitationtoken'


class AccountsModeldetails(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=100)
    provider = models.CharField(max_length=100)
    api_key = models.CharField(max_length=500)
    endpoint = models.CharField(max_length=500)
    model = models.CharField(max_length=50)
    api_version = models.CharField(max_length=50)

    class Meta:
        managed = False
        db_table = 'accounts_modeldetails'


class AccountsOrganization(models.Model):
    id = models.UUIDField(primary_key=True)
    name = models.CharField(max_length=255, blank=True, null=True)
    owner = models.IntegerField(blank=True, null=True)
    logo = models.CharField(max_length=1000, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    model_status = models.JSONField()

    class Meta:
        managed = False
        db_table = 'accounts_organization'


class AccountsOrganizationeventlog(models.Model):
    id = models.BigAutoField(primary_key=True)
    event_type = models.CharField(max_length=20)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    organization = models.ForeignKey(AccountsOrganization, models.DO_NOTHING, blank=True, null=True)
    user = models.ForeignKey('AuthUser', models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'accounts_organizationeventlog'


class AccountsOrganizationmember(models.Model):
    id = models.BigAutoField(primary_key=True)
    email = models.CharField(max_length=254)
    role = models.CharField(max_length=255)
    added_to_organization = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    invitation_accepted = models.BooleanField()
    organization = models.ForeignKey(AccountsOrganization, models.DO_NOTHING)
    user = models.ForeignKey('AccountsProfile', models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'accounts_organizationmember'
        unique_together = (('organization', 'email'),)


class AccountsPlansandfeature(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=100)
    allowed_no_of_projects = models.CharField(max_length=100)
    allowed_no_of_content = models.CharField(max_length=100)
    allowed_no_of_queries = models.CharField(max_length=100)
    allowed_no_of_suburls = models.CharField(max_length=5)
    plan_data_message = models.JSONField(blank=True, null=True)
    sub_text = models.CharField(max_length=100, blank=True, null=True)
    price = models.CharField(max_length=100, blank=True, null=True)
    is_call_support_enabled = models.BooleanField()
    can_change_branding = models.BooleanField()
    can_show_attachments = models.BooleanField()
    can_memorize = models.BooleanField()
    can_get_response_from_gpt = models.BooleanField()
    can_learn_info = models.BooleanField()

    class Meta:
        managed = False
        db_table = 'accounts_plansandfeature'


class AccountsProfile(models.Model):
    id = models.BigAutoField(primary_key=True)
    updated_at = models.DateTimeField()
    address = models.CharField(max_length=200, blank=True, null=True)
    billing_address = models.TextField(blank=True, null=True)
    profile_image_url = models.CharField(max_length=1000, blank=True, null=True)
    no_of_queries = models.TextField()
    no_of_content = models.TextField()
    no_of_projects = models.CharField(max_length=100)
    free_plan_used = models.BooleanField()
    plan_expiry_at = models.DateTimeField(blank=True, null=True)
    plan_created_at = models.DateTimeField()
    is_plan_expired = models.BooleanField()
    is_canceled_monthly_pay = models.BooleanField()
    is_query_limit_expired = models.BooleanField()
    is_changing_plan = models.BooleanField()
    is_account_deleted = models.BooleanField()
    can_share_chat = models.BooleanField()
    is_active = models.BooleanField()
    created_organization = models.OneToOneField(AccountsOrganization, models.DO_NOTHING, blank=True, null=True)
    user = models.OneToOneField('AuthUser', models.DO_NOTHING)
    last_selected_organization = models.ForeignKey(AccountsOrganization, models.DO_NOTHING, related_name='accountsprofile_last_selected_organization_set', blank=True, null=True)
    no_of_conversations = models.IntegerField()

    class Meta:
        managed = False
        db_table = 'accounts_profile'


class AuthGroup(models.Model):
    name = models.CharField(unique=True, max_length=150)

    class Meta:
        managed = False
        db_table = 'auth_group'


class AuthGroupPermissions(models.Model):
    id = models.BigAutoField(primary_key=True)
    group = models.ForeignKey(AuthGroup, models.DO_NOTHING)
    permission = models.ForeignKey('AuthPermission', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'auth_group_permissions'
        unique_together = (('group', 'permission'),)


class AuthPermission(models.Model):
    name = models.CharField(max_length=255)
    content_type = models.ForeignKey('DjangoContentType', models.DO_NOTHING)
    codename = models.CharField(max_length=100)

    class Meta:
        managed = False
        db_table = 'auth_permission'
        unique_together = (('content_type', 'codename'),)


class AuthUser(models.Model):
    password = models.CharField(max_length=128)
    last_login = models.DateTimeField(blank=True, null=True)
    is_superuser = models.BooleanField()
    username = models.CharField(unique=True, max_length=150)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    email = models.CharField(max_length=254)
    is_staff = models.BooleanField()
    is_active = models.BooleanField()
    date_joined = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'auth_user'


class AuthUserGroups(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)
    group = models.ForeignKey(AuthGroup, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'auth_user_groups'
        unique_together = (('user', 'group'),)


class AuthUserUserPermissions(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)
    permission = models.ForeignKey(AuthPermission, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'auth_user_user_permissions'
        unique_together = (('user', 'permission'),)


class AuthtokenToken(models.Model):
    key = models.CharField(primary_key=True, max_length=40)
    created = models.DateTimeField()
    user = models.OneToOneField(AuthUser, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'authtoken_token'


class ChatbotChatconversation(models.Model):
    class Status(models.TextChoices):
        LIVE = 'live', 'Live'
        COMPLETED = 'completed', 'Completed'
        SESSION_OUT = 'session_out', 'Session Out'

    class Channel(models.TextChoices):
        CHAT_PAGE = 'chat_page', 'Shared Link'  # shared link
        CHAT_BOX = 'chat_box', 'Website'  # embed bot
        TEAMS = 'teams', 'MS Teams'
        WHATSAPP = 'whatsapp', 'WhatsApp'
        SLACK = 'slack', 'Slack'
        INTERNAL = 'internal', 'ProGpt Internal'
        MOBILE = 'mobile', 'Mobile App'
    id = models.UUIDField(primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    conversation_name = models.CharField(max_length=5000)
    name_show = models.CharField(max_length=5000)
    profile_image_url = models.CharField(max_length=1000, blank=True, null=True)
    feedback_score = models.JSONField()
    feedback_score_updated_at = models.DateTimeField(blank=True, null=True)
    is_share_enabled = models.BooleanField()
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)
    channel = models.CharField(max_length=20, choices=Channel.choices)
    is_external = models.BooleanField()
    sentiment = models.JSONField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    summary = models.TextField()
    channel_conversation_id = models.UUIDField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'chatbot_chatconversation'


class ChatbotChatmessage(models.Model):
    id = models.UUIDField(primary_key=True)
    user_message = models.TextField()
    bot_message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_liked = models.BooleanField(blank=True, null=True)
    is_disliked = models.BooleanField(blank=True, null=True)
    conversation = models.ForeignKey(ChatbotChatconversation, models.DO_NOTHING)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'chatbot_chatmessage'


class ChatbotChatunanswered(models.Model):
    id = models.BigAutoField(primary_key=True)
    project = models.CharField(max_length=255, blank=True, null=True)
    question = models.TextField()

    class Meta:
        managed = False
        db_table = 'chatbot_chatunanswered'


class ChatbotEmbeddingLiked(models.Model):
    user_message = models.TextField()
    bot_message = models.TextField()
    embedding = models.TextField(blank=True, null=True)  # This field type is a guess.
    uuid_field = models.UUIDField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'chatbot_embedding_liked'


class ChatbotLeaduser(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=255)
    email = models.CharField(max_length=254)
    phone_number = models.CharField(max_length=20)
    score = models.FloatField()
    type = models.CharField(blank=True, null=True)
    detailed_score = models.JSONField(blank=True, null=True)
    last_chat_query_date = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = 'chatbot_leaduser'


class ChatbotProjectlead(models.Model):
    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True)
    lead = models.ForeignKey(ChatbotLeaduser, models.DO_NOTHING, blank=True, null=True)
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'chatbot_projectlead'


class DjangoAdminLog(models.Model):
    action_time = models.DateTimeField()
    object_id = models.TextField(blank=True, null=True)
    object_repr = models.CharField(max_length=200)
    action_flag = models.SmallIntegerField()
    change_message = models.TextField()
    content_type = models.ForeignKey('DjangoContentType', models.DO_NOTHING, blank=True, null=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'django_admin_log'


class DjangoApschedulerDjangojob(models.Model):
    id = models.CharField(primary_key=True, max_length=255)
    next_run_time = models.DateTimeField(blank=True, null=True)
    job_state = models.BinaryField()

    class Meta:
        managed = False
        db_table = 'django_apscheduler_djangojob'


class DjangoApschedulerDjangojobexecution(models.Model):
    id = models.BigAutoField(primary_key=True)
    status = models.CharField(max_length=50)
    run_time = models.DateTimeField()
    duration = models.DecimalField(max_digits=15, decimal_places=2, blank=True, null=True)
    finished = models.DecimalField(max_digits=15, decimal_places=2, blank=True, null=True)
    exception = models.CharField(max_length=1000, blank=True, null=True)
    traceback = models.TextField(blank=True, null=True)
    job = models.ForeignKey(DjangoApschedulerDjangojob, models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'django_apscheduler_djangojobexecution'
        unique_together = (('job', 'run_time'),)


class DjangoContentType(models.Model):
    app_label = models.CharField(max_length=100)
    model = models.CharField(max_length=100)

    class Meta:
        managed = False
        db_table = 'django_content_type'
        unique_together = (('app_label', 'model'),)


class DjangoMigrations(models.Model):
    id = models.BigAutoField(primary_key=True)
    app = models.CharField(max_length=255)
    name = models.CharField(max_length=255)
    applied = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'django_migrations'


class DjangoSession(models.Model):
    session_key = models.CharField(primary_key=True, max_length=40)
    session_data = models.TextField()
    expire_date = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'django_session'


class NotificationsLeadnotification(models.Model):
    id = models.BigAutoField(primary_key=True)
    email = models.CharField(max_length=254)
    is_enabled = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING)
    time_period = models.CharField(blank=True, null=True)
    last_sent_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'notifications_leadnotification'


class NotificationsLeadnotificationLeadTypes(models.Model):
    id = models.BigAutoField(primary_key=True)
    leadnotification = models.ForeignKey(NotificationsLeadnotification, models.DO_NOTHING)
    leadtypeoption = models.ForeignKey('NotificationsLeadtypeoption', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'notifications_leadnotification_lead_types'
        unique_together = (('leadnotification', 'leadtypeoption'),)


class NotificationsLeadtypeoption(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(unique=True, max_length=20)

    class Meta:
        managed = False
        db_table = 'notifications_leadtypeoption'


class ProjectsApikey(models.Model):
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=100)
    key = models.UUIDField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING)
    organization = models.ForeignKey(AccountsOrganization, models.DO_NOTHING, blank=True, null=True)
    api_type = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = 'projects_apikey'


class ProjectsBucketdata(models.Model):
    id = models.UUIDField(primary_key=True)
    bucket_name = models.CharField(max_length=255)
    aws_access_key_id = models.CharField(max_length=256)
    aws_secret_access_key = models.CharField(max_length=256)
    aws_region = models.CharField(max_length=100)
    prefix_list = models.JSONField()
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    is_active = models.BooleanField()
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_bucketdata'
        unique_together = (('project', 'bucket_name', 'aws_region'),)


class ProjectsChatbotconfiguration(models.Model):
    id = models.UUIDField(primary_key=True)
    application_id = models.CharField(max_length=255)
    application_secret = models.CharField(max_length=255)
    tenant_id = models.CharField(max_length=255)
    type = models.CharField(max_length=255, blank=True, null=True)
    url = models.CharField(max_length=255, blank=True, null=True)
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_chatbotconfiguration'


class ProjectsDatabasemetadata(models.Model):
    id = models.BigAutoField(primary_key=True)
    metadata = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = 'projects_databasemetadata'


class ProjectsDatachunkprocess(models.Model):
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
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=500)
    chunk_index = models.IntegerField(blank=True, null=True)
    start_page = models.IntegerField(blank=True, null=True)
    confluence_config = models.JSONField(blank=True, null=True)
    data_url = models.CharField(max_length=200)
    end_page = models.IntegerField(blank=True, null=True)
    status = models.CharField(max_length=20)
    result_data = models.JSONField(default=list)
    website_response_status = models.CharField(max_length=5)
    website_html_response = models.TextField()
    error = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    data_source = models.ForeignKey('ProjectsDatasource', models.DO_NOTHING)
    sub_urls = models.JSONField(blank=True, null=True)
    confluence_config = models.JSONField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_datachunkprocess'
        unique_together = (('name', 'data_url', 'data_source'),)


class ProjectsDatasource(models.Model):
    Confluence = 'confluence'
    Uploads = 'uploads'
    WebURL = 'webUrl'
    Database = 'database'
    SiteMap = 'sitemap'
    AWS_S3 = 'aws_s3'
    OneDrive = 'onedrive'
    GoogleDrive = 'google_drive'

    MEDIA_TYPE = [(Confluence, 'confluence'), (Uploads, 'uploads'), (WebURL, 'webUrl'), (Database, 'database'), (SiteMap, 'sitemap'), (AWS_S3, 'aws_s3'), (OneDrive, 'onedrive'), (GoogleDrive, 'google_drive')]
    OK = 'ok'
    PENDING = 'pending'
    ERROR = 'error'
    IN_PROGRESS = 'in-progress'
    EVENT_CHOICES = [
        (OK, 'ok'),
        (PENDING, 'pending'),
        (IN_PROGRESS, 'in-progress'),
        (ERROR, 'error'),
    ]
    id = models.BigAutoField(primary_key=True)
    data_url = models.CharField(max_length=5000)
    name = models.CharField(max_length=5000)
    type = models.CharField(max_length=50)
    crawled_status = models.CharField(max_length=100)
    index_status = models.CharField(max_length=100)
    confluence_username = models.CharField(max_length=254, blank=True, null=True)
    confluence_api_key = models.CharField(max_length=500)
    is_fetch_attachments_enabled = models.BooleanField()
    is_deleted = models.BooleanField()
    updated_at = models.DateTimeField()
    created_at = models.DateTimeField()
    db_username = models.CharField(max_length=255, blank=True, null=True)
    db_password = models.CharField(max_length=255, blank=True, null=True)
    db_host = models.CharField(max_length=255, blank=True, null=True)
    db_port = models.IntegerField(blank=True, null=True)
    db_type = models.CharField(max_length=255, blank=True, null=True)
    times_crawled = models.IntegerField()
    crawl_start_time = models.DateTimeField(blank=True, null=True)
    crawl_end_time = models.DateTimeField(blank=True, null=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING, blank=True, null=True)
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING, blank=True, null=True)
    auto_crawl_time = models.CharField(max_length=50, blank=True, null=True)
    error_message = models.TextField()
    summary = models.TextField()
    bucket_data = models.ForeignKey(ProjectsBucketdata, models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_datasource'


class ProjectsEventlog(models.Model):
    id = models.BigAutoField(primary_key=True)
    event_type = models.CharField(max_length=20)
    message = models.TextField()
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    data_source = models.ForeignKey(ProjectsDatasource, models.DO_NOTHING, blank=True, null=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING, blank=True, null=True)
    project = models.ForeignKey('ProjectsProject', models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_eventlog'


class ProjectsGoogledrivetoken(models.Model):
    id = models.BigAutoField(primary_key=True)
    access_token = models.TextField()
    user_email = models.TextField()
    refresh_token = models.TextField()
    expires_at = models.TextField()
    created_at = models.DateTimeField()
    user_id = models.ForeignKey(AuthUser, models.DO_NOTHING)
    project_id = models.ForeignKey('ProjectsProject', models.DO_NOTHING, blank=True, null=True)
    temp_project_id = models.CharField(max_length=36, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_googledrivetoken'


class ProjectsMicrosofttoken(models.Model):
    id = models.BigAutoField(primary_key=True)
    access_token = models.TextField()
    refresh_token = models.TextField()
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField()
    user = models.ForeignKey(AuthUser, models.DO_NOTHING)
    user_email = models.CharField(max_length=254, blank=True, null=True)
    project_id = models.ForeignKey('ProjectsProject', models.DO_NOTHING, blank=True, null=True)
    temp_project_id = models.CharField(max_length=36, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_microsofttoken'


class ProjectsProject(models.Model):
    id = models.UUIDField(primary_key=True)
    name = models.CharField(max_length=250)
    chroma_db_path = models.CharField(max_length=500)
    data_retention = models.TextField()
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    organization = models.ForeignKey(AccountsOrganization, models.DO_NOTHING, blank=True, null=True)
    user = models.ForeignKey(AuthUser, models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_project'


class ProjectsProjectmember(models.Model):
    id = models.BigAutoField(primary_key=True)
    email = models.CharField(max_length=254)
    role = models.CharField(max_length=255)
    invitation_accepted = models.BooleanField()
    assigned_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    organization = models.ForeignKey(AccountsOrganization, models.DO_NOTHING)
    project = models.ForeignKey(ProjectsProject, models.DO_NOTHING)
    user = models.ForeignKey(AccountsProfile, models.DO_NOTHING, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_projectmember'
        unique_together = (('project', 'email'),)


class ProjectsProjectsetting(models.Model):
    id = models.BigAutoField(primary_key=True)
    logo_image_url = models.CharField(max_length=1000, blank=True, null=True)
    background_image_url = models.CharField(max_length=1000, blank=True, null=True)
    theme_color = models.CharField(max_length=100, blank=True, null=True)
    custom_persona = models.TextField(blank=True, null=True)
    chatbot_ending_msg = models.CharField(max_length=1000, blank=True, null=True)
    custom_prompt = models.CharField(max_length=1000, blank=True, null=True)
    is_progpt_branding_enabled = models.BooleanField(blank=True, null=True)
    is_citation_show_enabled = models.BooleanField(blank=True, null=True)
    citation_view_type = models.CharField(max_length=200)
    is_sharing_enabled = models.BooleanField()
    is_memorization_enabled = models.BooleanField()
    is_gpt_response_enabled = models.BooleanField()
    chatbot_dimension_data = models.JSONField(blank=True, null=True)
    launcher_icon = models.CharField(max_length=1000, blank=True, null=True)
    persona_title = models.CharField(max_length=1000)
    combined_model_id = models.IntegerField()
    qa_model_id = models.IntegerField()
    text_colour = models.CharField(max_length=100, blank=True, null=True)
    header_color = models.CharField(max_length=100, blank=True, null=True)
    header_text_color = models.CharField(max_length=100, blank=True, null=True)
    is_collecting_leads = models.BooleanField()
    content_count = models.IntegerField()
    project = models.OneToOneField(ProjectsProject, models.DO_NOTHING)
    is_embedded_enabled = models.BooleanField()
    is_sound_enabled = models.BooleanField()
    is_voice_input_enabled = models.BooleanField()
    embedded_website = models.JSONField(blank=True, null=True)
    custom_persona_type = models.CharField(max_length=100, blank=True, null=True)
    embed_app_name = models.JSONField(blank=True, null=True)
    mobile_bot_dimension = models.JSONField(blank=True, null=True)
    mobile_bot_enabled = models.BooleanField()
    sub_domain = models.JSONField(blank=True, null=True)
    context_prompt = models.JSONField(blank=True, null=True)
    is_context_prompt_enabled = models.BooleanField()
    custom_greeting_message = models.CharField(max_length=1000, blank=True, null=True)
    is_custom_greeting_message_enabled = models.BooleanField()

    class Meta:
        managed = False
        db_table = 'projects_projectsetting'


class ProjectsSlackintegration(models.Model):
    id = models.BigAutoField(primary_key=True)
    workspace_id = models.CharField(max_length=255)
    slack_access_token = models.TextField()
    bot_user_id = models.CharField(max_length=255, blank=True, null=True)
    team_name = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField()
    active_agent_id = models.CharField(max_length=255, blank=True, null=True)
    agent_id = models.CharField(max_length=255, blank=True, null=True)
    organization_id = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        managed = False
        db_table = 'projects_slackintegration'


class TeamsConversationState(models.Model):
    id = models.BigAutoField(primary_key=True)
    user_email = models.CharField(unique=True, max_length=254)
    project_id = models.UUIDField()
    project_name = models.CharField(max_length=255)
    last_updated = models.DateTimeField()

    class Meta:
        managed = False
        db_table = 'teams_conversation_state'
