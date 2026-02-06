from rest_framework import serializers
from .models import ProjectSetting, Project, DataSource, DataChunkProcess, BucketData, Tag
from accounts.models import PlansAndFeature, Profile, FeatureAccess
from projects.models import ProjectMember, ChatBotConfiguration, ApiKey
from django.contrib.auth.models import User
from accounts.serializers import AddMembersSerializer
from super_admin.models import SuperAgentCustomization


class CreateProjectSerializer(serializers.Serializer):
    project_name = serializers.CharField()
    is_public = serializers.BooleanField(default=True)


class URLProjectSerializer(serializers.Serializer):
    id = serializers.CharField(required=False)
    url_keys = serializers.ListField()
    file_value = serializers.CharField(required=False)


class SitemapProjectSerializer(serializers.Serializer):
    id = serializers.CharField(required=False)
    sitemap_key = serializers.ListField()


class ProjectSettingSerializer(serializers.ModelSerializer):
    background_image = serializers.ImageField(required=False)
    logo_image = serializers.ImageField(required=False)
    launcher_image = serializers.ImageField(required=False)

    class Meta:
        model = ProjectSetting
        fields = '__all__'


class SuperAgentCustomizationSerializer(serializers.ModelSerializer):
    background_image = serializers.ImageField(required=False)
    logo_image = serializers.ImageField(required=False)
    launcher_image = serializers.ImageField(required=False)

    class Meta:
        model = SuperAgentCustomization
        fields = '__all__'


class ConfluenceProjectSerializer(serializers.Serializer):
    project_id = serializers.CharField(required=False)
    username = serializers.CharField()
    confluence_url = serializers.CharField()
    api_key = serializers.CharField()
    space_keys_json = serializers.ListField()
    id = serializers.UUIDField()


class PDFProjectSerializer(serializers.Serializer):
    hidden_files = serializers.ListField(child=serializers.FileField(), write_only=True)


class PDFManageFilesSerializer(serializers.Serializer):
    project_id = serializers.CharField()
    file_name = serializers.CharField(allow_blank=True, required=False)


class ProjectNameSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = '__all__'


class DataSourceSerializer(serializers.Serializer):
    data_id_list = serializers.ListField()
    id = serializers.CharField()

    class Meta:
        model = DataSource
        fields = '__all__'


class DashBoardBodySerializer(serializers.Serializer):
    selected_value = serializers.CharField()


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = '__all__'


class GETProjectBodySerializer(serializers.Serializer):
    project = serializers.CharField()


class ProjectBodySerializer(serializers.Serializer):
    project_title = serializers.CharField()


class ChatbotUserexperienceBody(serializers.Serializer):
    project_id = serializers.CharField()


from rest_framework import serializers


class ProjectSettingChatbotConversationSerializer(serializers.Serializer):
    is_citation_show_enabled = serializers.BooleanField(required=False)
    is_progpt_branding_enabled = serializers.BooleanField(required=False)
    citation_view_type = serializers.CharField(required=False)
    is_memorization_enabled = serializers.BooleanField(required=False)
    is_gpt_response_enabled = serializers.BooleanField(required=False)
    is_collecting_leads = serializers.BooleanField(required=False)
    chatbot_ending_msg = serializers.CharField(required=False, allow_blank=True)
    is_sound_enabled = serializers.BooleanField(required=False)
    is_voice_input_enabled = serializers.BooleanField(required=False)
    is_image_video_response_enabled = serializers.BooleanField(required=False)

    custom_greeting_message = serializers.CharField(required=False, allow_blank=True)
    is_context_prompt_enabled = serializers.BooleanField(required=False)
    context_prompt = serializers.JSONField(required=False)
    is_custom_greeting_message_enabled = serializers.BooleanField(required=False)

    def __init__(self, *args, **kwargs):
        user_plan = kwargs.pop('user_plan', None)
        super().__init__(*args, **kwargs)

        if user_plan == 'free':
            restricted_fields = ['is_memorization_enabled', 'is_gpt_response_enabled', 'is_progpt_branding_enabled', 'is_collecting_leads', 'is_voice_input_enabled', 'is_image_video_response_enabled']
            for field_name in restricted_fields:
                self.fields.pop(field_name, None)
        elif user_plan == 'standard':
            restricted_fields = ['is_gpt_response_enabled', 'is_progpt_branding_enabled', 'is_voice_input_enabled', 'is_image_video_response_enabled']
            for field_name in restricted_fields:
                self.fields.pop(field_name, None)

    def validate_context_prompt(self, value):
        if isinstance(value, list):
            return {"prompt": value, "heading": ""}

        if isinstance(value, dict):
            value.setdefault("prompt", [])
            value.setdefault("heading", "")
            return value

        raise serializers.ValidationError("context_prompt must be a list or dict.")


class ProjectSettingChatbotCustompersonaSerializer(serializers.Serializer):
    project_id = serializers.CharField()
    custom_prompt = serializers.CharField(default='', allow_blank=True)


class ProjectSettingConfluenceContent(serializers.Serializer):
    email = serializers.EmailField()
    project_id = serializers.CharField()


class NotUUIDserializer(serializers.Serializer):
    project_id = serializers.CharField()


class DataSourceModelSerializers(serializers.ModelSerializer):
    class Meta:
        model = DataSource
        fields = '__all__'


class DataChunkModelSerializers(serializers.ModelSerializer):
    class Meta:
        model = DataChunkProcess
        fields = (
            'pk',
            'data_url',
            'status',
            'website_response_status',
        )


class ProjectSettingUploadFilesSerializer(serializers.Serializer):
    id = serializers.CharField()
    file_value = serializers.CharField(allow_blank=True, required=False)
    hidden_files = serializers.ListField(child=serializers.FileField(), write_only=True, required=True)


class ProjectSettingManageConfluenceSerializer(serializers.Serializer):
    project_id = serializers.CharField()
    file_name = serializers.CharField(required=False)


class BulkRecrawlSerializers(serializers.Serializer):
    id = serializers.UUIDField()
    selected_data = serializers.ListField()


class ProfileUpdateSerializer(serializers.Serializer):
    firstname = serializers.CharField(required=False, max_length=200)
    lastname = serializers.CharField(required=False, max_length=200)


class Profile_UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['first_name', 'last_name']


class ProjectSettingManageURLSerializer(serializers.Serializer):
    project_id = serializers.CharField()
    name = serializers.CharField(required=False)


class CitationViewSerializers(serializers.Serializer):
    id = serializers.CharField()
    file_name = serializers.CharField()


class RefreshButtonBodySerializer(serializers.Serializer):
    type = serializers.CharField()
    url = serializers.CharField()
    project = serializers.CharField()
    fetch = serializers.CharField()


class RenameChatConversationBodySerializers(serializers.Serializer):
    chat_id = serializers.CharField()
    new_name = serializers.CharField()


class PlanFeaturesSerializer(serializers.ModelSerializer):
    time = serializers.SerializerMethodField()

    class Meta:
        model = PlansAndFeature
        fields = [
            'id',
            'name',
            'plan_data_message',
            'sub_text',
            'price',
            'time',
        ]

    def get_time(self, obj):
        return '/mo' if obj.price else ''


class BrowsePlansSerializer(serializers.Serializer):
    plans = serializers.ListField(child=PlanFeaturesSerializer())
    selected_plan = serializers.CharField()
    selected_plan_data = PlanFeaturesSerializer()


class ProfileModelAllSerializer(serializers.ModelSerializer):

    class Meta:
        model = Profile
        fields = '__all__'


class PlanFeaturesAllModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlansAndFeature
        fields = '__all__'


class BulkDeleteSerializer(serializers.Serializer):
    data_id_list = serializers.ListField()
    id = serializers.CharField()


class ProjectMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectMember
        fields = '__all__'

    def validate_role(self, value):
        """
        Check that the role provided is valid for the ProjectMember.
        """
        valid_roles = [ProjectMember.PROJECT_ADMIN, ProjectMember.PROJECT_USER, ProjectMember.END_USER]
        if value not in valid_roles:
            raise serializers.ValidationError('Invalid role specified.')
        return value


class AddMembersToMultipleProjectsSerializer(serializers.Serializer):
    project_id_list = serializers.ListField(child=serializers.UUIDField(), error_messages={'invalid': 'Invalid project ID.'})
    users_to_add = serializers.ListField(
        child=AddMembersSerializer(),
    )


class MemberUserSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=True)


class AddMembersToProjectSerializer(serializers.Serializer):
    users = serializers.ListField(child=MemberUserSerializer(), required=True, allow_empty=False)
    role = serializers.ChoiceField(
        choices=[
            (ProjectMember.PROJECT_ADMIN, 'Agent Admin'),
            (ProjectMember.PROJECT_USER, 'Agent User'),
            (ProjectMember.END_USER, 'End User'),
        ],
        allow_blank=False,
        required=True,
        error_messages={'invalid_choice': 'Invalid role. Please select admin, user, or end_user.'},
    )


class AddMemberToProjectsSerializer(serializers.Serializer):
    projects = serializers.ListField(
        child=serializers.UUIDField(),
        required=True,
        help_text='List of project IDs the member should be added to.',
    )
    role = serializers.ChoiceField(
        choices=['agent admin', 'agent user', 'end_user'],
        required=True,
        help_text='Role to assign to the member in the projects.',
    )


class ChatBotConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatBotConfiguration
        fields = '__all__'


class SendUrlLinkSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)


class ExtractSitemapSerializer(serializers.Serializer):
    urls = serializers.ListField(child=serializers.URLField())


class ApiKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = ApiKey
        fields = '__all__'
        read_only_fields = ['key', 'created_at', 'project']

    def create(self, validated_data):
        project = self.context['project']
        organization = self.context['organization']
        return ApiKey.objects.create(project=project, organization=organization, **validated_data)


class S3ProjectSerializer(serializers.Serializer):
    id = serializers.CharField(required=False)
    aws_keys = serializers.ListField()
    is_update_auto_crawl = serializers.BooleanField(required=False)


class FeatureAccessModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeatureAccess
        fields = '__all__'


class BucketDataSerializer(serializers.ModelSerializer):
    total_data_sources = serializers.ReadOnlyField()

    class Meta:
        model = BucketData
        fields = ['id', 'project', 'bucket_name', 'aws_region', 'prefix_list', 'user', 'created_at', 'updated_at', 'is_active', 'total_data_sources']
        read_only_fields = ['id', 'created_at', 'updated_at', 'total_data_sources']


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name']
