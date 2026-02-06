import uuid

from django.db import models
from django.utils import timezone
from pgvector.django import HnswIndex

# Create your models here.
from accounts.models import User
from projects.models import Project
from pgvector.django import VectorField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.contrib.postgres.fields import ArrayField


class ChatConversation(models.Model):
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
        END_USER_PLATFORM = 'end_user_platform', 'End User Platform'

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        blank=True,
    )
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.INTERNAL)
    channel_conversation_id = models.UUIDField(blank=True, null=True)
    summary = models.TextField(blank=True)
    is_external = models.BooleanField(default=False)
    id = models.UUIDField(default=uuid.uuid4, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=True, blank=True)  # allow NULL in DB  # allow empty in forms/serializers
    organization = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE)
    super_agent_map = models.ForeignKey('super_admin.SuperAgentMap', on_delete=models.SET_NULL, null=True, blank=True, help_text='Links conversation to specific super agent assignment')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    conversation_name = models.CharField(max_length=5000, help_text='Title or Name of conversation')
    name_show = models.CharField(max_length=5000, help_text="User name of conversation (user_name | Anonymous | lead_user_name)")
    project_lead = models.ForeignKey(
        'chatbot.ProjectLead',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text='Project Lead of conversation',
    )
    sentiment = models.JSONField(default=dict, null=True, blank=True)
    profile_image_url = models.CharField(max_length=1000, blank=True, null=True)
    feedback_score = models.JSONField(default=dict)
    feedback_score_updated_at = models.DateTimeField(null=True, blank=True)
    is_share_enabled = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        if not self.feedback_score:
            self.feedback_score = {'positive': 0, 'negative': 0, 'neutral': 0}
        if self.channel != self.Channel.INTERNAL:
            self.is_external = True

        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.conversation_name)


class ChatMessage(models.Model):
    id = models.UUIDField(default=uuid.uuid4, primary_key=True)
    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE)
    user_message = models.TextField()
    bot_message = models.TextField()
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_liked = models.BooleanField(default=False, null=True, blank=True)
    is_disliked = models.BooleanField(default=False, null=True, blank=True)
    has_audio = models.BooleanField(default=False)
    attachment_urls = ArrayField(models.URLField(max_length=1000), default=list, blank=True, null=True)


class ChatUnanswered(models.Model):
    project = models.CharField(max_length=255, blank=False, null=True)
    question = models.TextField()

    def __str__(self):
        return str(self.project)


class Embedding_liked(models.Model):
    id = models.AutoField(primary_key=True)
    user_message = models.TextField()
    bot_message = models.TextField()
    embedding = VectorField(dimensions=1536, null=True, blank=True)
    uuid_field = models.UUIDField(blank=True, null=True)

    class Meta:
        indexes = [
            HnswIndex(
                name="embedding_vectors_index",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            )
        ]


class TeamsConversationState(models.Model):
    user_email = models.EmailField(unique=True)
    project_id = models.UUIDField()
    project_name = models.CharField(max_length=255)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'teams_conversation_state'
        indexes = [
            models.Index(fields=['user_email']),
        ]

    def __str__(self):
        return f"{self.user_email} - {self.project_name}"


# class LeadCollection(models.Model):
#     project = models.ForeignKey(
#         Project,
#         on_delete=models.SET_NULL,
#         null=True,
#     )
#     chat_conversation = models.ForeignKey(
#         ChatConversation, on_delete=models.SET_NULL, null=True, blank=True
#     )
#     created_at = models.DateTimeField(auto_now_add=True)
#     name = models.CharField(max_length=255)
#     email = models.EmailField(null=False)
#     phone_number = models.CharField(max_length=20)

#     class Meta:
#         unique_together = ('project', 'email', 'phone_number')

#     def __str__(self):
#         return f'{self.name} - {self.email}'


class LeadUser(models.Model):
    HOT = 'Hot'
    WARM = 'Warm'
    COLD = 'Cold'
    LEAD_TYPE = [(HOT, 'Hot'), (WARM, 'Warm'), (COLD, 'Cold')]
    name = models.CharField(max_length=255)
    email = models.EmailField(null=False)
    phone_number = models.CharField(max_length=20)
    score = models.FloatField(default=0.0, validators=[MaxValueValidator(10.0)])
    type = models.CharField(default=COLD, choices=LEAD_TYPE, null=True, blank=True)
    detailed_score = models.JSONField(default=dict, null=True, blank=True)
    last_chat_query_date = models.DateTimeField(default=timezone.now, blank=True, null=True, help_text="Date of last chat query by lead")
    created_at = models.DateTimeField(auto_now_add=True)
    is_sent = models.BooleanField(default=False, help_text="Indicates if the lead has been sent to the sales team")

    def __str__(self):
        return f'{str(self.name)} - {str(self.email)}'


class ProjectLead(models.Model):
    lead = models.ForeignKey(LeadUser, on_delete=models.SET_NULL, null=True)
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
    )
    # chat_conversations= models.List(black, null, default=[])
    # chat_conversation = models.ForeignKey(ChatConversation, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{str(self.lead)} - {str(self.project)}'


class ConversationAttachmentEmbeddings(models.Model):
    conversation_id = models.UUIDField(null=False, blank=False, db_index=True, default=uuid.uuid4())
    embedding = VectorField(dimensions=1536, null=True, blank=True)
    content = models.TextField()
    metadata = models.JSONField(default=dict, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # class Meta: # indexing for future
    #     indexes = [
    #         HnswIndex(
    #             name="embedding_vectors_index",
    #             fields=["embedding"],
    #             m=16,
    #             ef_construction=64,
    #             opclasses=["vector_cosine_ops"],
    #         )
    #     ]
