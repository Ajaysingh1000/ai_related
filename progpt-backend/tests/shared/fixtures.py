import pytest
from tests.shared.factories import UserFactory, ProfileFactory, OrganizationFactory, ProjectFactory, ProjectMemberFactory, ChatConversationFactory, ChatMessageFactory, ProjectSettingFactory, OrganizationMemberFactory, DataSourceFactory, EventLogFactory, SlackIntegrationFactory
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken


@pytest.fixture
def user(db):
    user = UserFactory()
    ProfileFactory(user=user)
    return user


@pytest.fixture
def profile(user):
    return user.profile


@pytest.fixture
def organization():
    return OrganizationFactory()


@pytest.fixture
def organization_member():
    return OrganizationMemberFactory()


@pytest.fixture
def project(user, organization):
    return ProjectFactory(user=user, organization=organization)


@pytest.fixture
def project_setting(project):
    return ProjectSettingFactory(project=project)


@pytest.fixture
def project_member(project, profile):
    return ProjectMemberFactory(project=project, organization=project.organization, user=profile)


@pytest.fixture
def data_source(project):
    return DataSourceFactory(project=project)


@pytest.fixture
def event_log(project, data_source, user):
    return EventLogFactory(project=project, data_source=data_source, user=user)


@pytest.fixture
def chat_converation(project):
    return ChatConversationFactory(project=project, organization=project.organization)


@pytest.fixture
def chat_message(chat_converation):
    return ChatMessageFactory(conversation=chat_converation)


@pytest.fixture
def user_with_token(user):
    from progpt_backend.enums import Platform, UserType
    refresh = RefreshToken.for_user(user)
    refresh['platform'] = Platform.MAIN
    refresh['user_type'] = UserType.MAIN_USER
    access_token = str(refresh.access_token)
    return user, access_token


@pytest.fixture
def authenticated_client(user_with_token):
    _, token = user_with_token
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.fixture
def slack_integration(organization, project):
    return SlackIntegrationFactory(
        organization_id=str(organization.id),
        agent_id=str(project.id),
        workspace_id='T123456',
        bot_user_id='U123456',
        team_name='Test Team',
    )
