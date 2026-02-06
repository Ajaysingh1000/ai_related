import factory
import uuid
from django.contrib.auth import get_user_model
from accounts.models import Profile, OrganizationMember, PlansAndFeature, FeatureAccess, ModelDetails
from projects.models import Organization, Project, ProjectMember, ProjectSetting, DataSource, EventLog, MicrosoftToken, DataChunkProcess, ChatBotConfiguration, SlackIntegration, ApiKey
from chatbot.models import ChatConversation, ChatMessage
from django.utils import timezone

User = get_user_model()


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda o: f"{o.username}@example.com")
    password = factory.PostGenerationMethodCall('set_password', 'password123')
    is_active = True


class ProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Profile

    user = factory.SubFactory(UserFactory)


class OrganizationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Organization

    name = factory.Sequence(lambda n: f"Org{n}")
    subdomain = factory.Sequence(lambda n: f"org{n}")


class OrganizationMemberFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrganizationMember

    organization = factory.SubFactory(OrganizationFactory)
    user = factory.SubFactory(ProfileFactory)
    role = OrganizationMember.OWNER  # Or any role
    email = factory.LazyAttribute(lambda o: o.user.user.email)
    invitation_accepted = True


class ProjectFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Project

    name = factory.Sequence(lambda n: f"Project{n}")
    user = factory.SubFactory(UserFactory)
    organization = factory.SubFactory(OrganizationFactory)
    created_at = factory.LazyFunction(timezone.now)


class ProjectSettingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProjectSetting

    project = factory.SubFactory(ProjectFactory)


class ProjectMemberFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProjectMember

    project = factory.SubFactory(ProjectFactory)
    organization = factory.LazyAttribute(lambda o: o.project.organization)
    user = factory.SubFactory(ProfileFactory)
    role = ProjectMember.PROJECT_ADMIN
    invitation_accepted = True


class ChatConversationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatConversation

    project = factory.SubFactory(ProjectFactory)
    user = factory.LazyAttribute(lambda o: o.project.user)
    organization = factory.LazyAttribute(lambda o: o.project.organization)
    is_external = True
    channel = ChatConversation.Channel.CHAT_BOX


class ChatMessageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatMessage

    conversation = factory.SubFactory(ChatConversationFactory)
    user = factory.LazyAttribute(lambda o: o.conversation.user)
    user_message = "Hi"
    bot_message = "Hello"


class DataSourceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DataSource

    name = factory.Sequence(lambda n: f"DataSource{n}")
    project = factory.SubFactory(ProjectFactory)


class EventLogFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = EventLog

    project = factory.SubFactory(ProjectFactory)
    data_source = factory.SubFactory(DataSourceFactory)
    user = factory.SubFactory(UserFactory)


class PlansAndFeatureFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PlansAndFeature

    can_change_branding = False
    can_show_attachments = False
    can_memorize = False
    can_get_response_from_gpt = False
    can_learn_info = False


class FeatureAccessFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FeatureAccess

    plan_name = factory.SubFactory(PlansAndFeatureFactory)
    profile_user = factory.SubFactory(ProfileFactory)


class MicrosoftTokenFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MicrosoftToken

    user = factory.SubFactory(UserFactory)
    user_email = factory.Faker('email')
    access_token = factory.Faker('uuid4')
    refresh_token = factory.Faker('uuid4')
    expires_at = factory.Faker('future_datetime', end_date='+30d')
    project_id = None
    temp_project_id = None


class ModelDetailsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ModelDetails

    name = factory.Sequence(lambda n: f"Model{n}")
    provider = "OpenAI"
    model = "gpt-4"
    api_key = "test_key"
    endpoint = "https://api.openai.com"


class DataChunkProcessFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DataChunkProcess

    data_source = factory.SubFactory(DataSourceFactory)
    name = factory.Sequence(lambda n: f"chunk_{n}")
    data_url = factory.LazyAttribute(lambda o: f"https://example.com/{o.name}")
    status = DataChunkProcess.OK


class ChatBotConfigurationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ChatBotConfiguration

    application_id = factory.Faker('uuid4')
    application_secret = factory.Faker('uuid4')
    tenant_id = factory.Faker('uuid4')
    project = factory.SubFactory(ProjectFactory)
    type = None
    url = None


class SlackIntegrationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SlackIntegration

    organization_id = factory.Faker('uuid4')
    agent_id = factory.Faker('uuid4')
    workspace_id = factory.Faker('uuid4')
    slack_access_token = factory.Faker('uuid4')
    bot_user_id = factory.Faker('uuid4')
    team_name = factory.Faker('company')
    active_agent_id = factory.Faker('uuid4')
    created_at = factory.Faker('date_time_this_decade')


class ApiKeyFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ApiKey

    name = factory.Sequence(lambda n: f"API Key{n}")
    key = factory.LazyFunction(uuid.uuid4)
    project = factory.SubFactory(ProjectFactory)
    organization = factory.SelfAttribute('project.organization')
    api_type = ApiKey.SLACK
