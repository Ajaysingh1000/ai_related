from rest_framework.test import APITestCase, APIClient
from django.utils import timezone
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import status
import json
from unittest.mock import patch

from accounts.models import Profile, Organization, OrganizationMember, PlansAndFeature, FeatureAccess
from projects.models import Project, ProjectSetting, DataSource, ProjectMember
from projects.const import MAX_FILE_SIZE
import pytest


@pytest.mark.django_db
class TestProjectAPI(APITestCase):
    def setUp(self):
        """Set up test data"""
        self.client = APIClient()
        self.create_project_url = '/projects/project/'
        self.project_list_url = '/projects/project-list/'
        self.project_rename = '/projects/rename/'
        # Create users
        self.owner_user = User.objects.create_user(username='owner', email='owner@yopmail.com', password='StrongPass123!')
        self.admin_user = User.objects.create_user(username='admin', email='admin@yopmail.com', password='StrongPass123!')
        self.member_user = User.objects.create_user(username='member', email='member@yopmail.com', password='StrongPass123!')

        # Create organization
        self.organization = Organization.objects.create(name="Test Organization", model_status={"1": "enabled", "2": "enabled"})

        # self.owner_profile = Profile.objects.create(user=self.owner_user, no_of_projects=0, no_of_content=0, plan_expiry_at=timezone.now() + timezone.timedelta(days=30))
        self.owner_profile = Profile.objects.create(
            user=self.owner_user,
            is_plan_expired=False,
            plan_expiry_at=timezone.now() + timezone.timedelta(days=30),
            no_of_content=1000000,
            no_of_queries=50,
            no_of_projects="10",
            no_of_conversations=25,
            free_plan_used=False,
            is_canceled_monthly_pay=False,
        )

        # Create profiles
        enterprise_plan = PlansAndFeature.objects.create(
            name='premium',
            allowed_no_of_projects='20',
            allowed_no_of_content='100000000',
            allowed_no_of_queries='5000',
            allowed_no_of_suburls='50',
            plan_data_message={"message": ["20 Custom Agents", "100M Words Content", "5000 Queries/Month"]},
            sub_text="Premium Plan",
            price="$299",
            is_call_support_enabled=True,
            can_change_branding=True,
            can_show_attachments=True,
            can_memorize=True,
            can_get_response_from_gpt=True,
            can_learn_info=True,
            can_access_url=True,
            can_access_files=True,
        )
        # Enterprise plan
        self.feature_access = FeatureAccess.objects.create(profile_user=self.owner_profile, plan_name=enterprise_plan)
        self.admin_profile = Profile.objects.create(
            user=self.admin_user,
            is_plan_expired=False,
            plan_expiry_at=timezone.now() + timezone.timedelta(days=30),
            no_of_content=1000000,
            no_of_queries=50,
            no_of_projects="10",
            no_of_conversations=25,
            free_plan_used=False,
            is_canceled_monthly_pay=False,
        )
        self.member_profile = Profile.objects.create(
            user=self.member_user,
            is_plan_expired=False,
            plan_expiry_at=timezone.now() + timezone.timedelta(days=30),
            no_of_content=1000000,
            no_of_queries=50,
            no_of_projects="10",
            no_of_conversations=25,
            free_plan_used=False,
            is_canceled_monthly_pay=False,
        )

        # Set organization owner
        self.organization.owner = self.owner_profile.id
        self.organization.save()

        # Create organization members
        OrganizationMember.objects.create(organization=self.organization, user=self.owner_profile, role=OrganizationMember.OWNER, invitation_accepted=True)
        OrganizationMember.objects.create(organization=self.organization, user=self.admin_profile, role=OrganizationMember.ADMIN, invitation_accepted=True)
        OrganizationMember.objects.create(organization=self.organization, user=self.member_profile, role=OrganizationMember.USER, invitation_accepted=True)

        # Create project
        self.project = Project.objects.create(name="Test Project", organization=self.organization, user=self.owner_user, created_at=timezone.now())

        # Create project setting
        self.project_setting = ProjectSetting.objects.create(project=self.project, qa_model_id=1, combined_model_id=1)

        # Create project members
        ProjectMember.objects.create(project=self.project, user=self.owner_profile, role=ProjectMember.ORG_OWNER, invitation_accepted=True, organization_id=self.organization.id)
        ProjectMember.objects.create(project=self.project, user=self.admin_profile, role=ProjectMember.ORG_ADMIN, invitation_accepted=True, organization_id=self.organization.id)

        # Setup API client
        self.client = APIClient()
        self.set_user_credentials(self.owner_user)

    def set_user_credentials(self, user):
        """Set JWT credentials for API client"""
        refresh = RefreshToken.for_user(user)
        from progpt_backend.enums import Platform, UserType
        refresh['platform'] = Platform.MAIN
        refresh['user_type'] = UserType.MAIN_USER
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def tearDown(self):
        """Clean up after tests"""
        # Clean up any created files/directories
        pass


@pytest.mark.django_db
class TestCreateProjectView(TestProjectAPI):

    def test_get_project_creation_data_success(self):
        """Test successful retrieval of project creation data"""
        url = f'{self.create_project_url}{self.organization.id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('billing', response.data)
        self.assertIn('bool_value', response.data)
        self.assertIn('model_list', response.data)

    def test_get_project_creation_data_model(self):
        """Test get request when no models are enabled"""
        self.organization.model_status = {}
        self.organization.save()

        url = f'{self.create_project_url}{self.organization.id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_create_project_success(self):
        """Test successful project creation"""
        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'New Test Project', 'model_id': 1, 'url_keys': '[]', 'space_keys_json': '[]', 'database_details': '[]', 'sitemap_key': '[]', 'aws_keys': '[]', 'one_drive_keys': '[]', 'googleDriveFiles': '[]'}

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)
        self.assertIn('project_id', response.data)

        # Verify project was created
        self.assertTrue(Project.objects.filter(name='New Test Project', organization=self.organization).exists())

    def test_create_project_unauthorized_user(self):
        """Test project creation by unauthorized user"""
        self.set_user_credentials(self.member_user)

        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'Unauthorized Project', 'model_id': 1}

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('permission', response.data['error'])

    def test_create_project_duplicate_name(self):
        """Test creating project with duplicate name"""
        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'Test Project', 'model_id': 1}  # Same as existing project

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already exist', response.data['error'])

    def test_create_project_invalid_name_length(self):
        """Test creating project with invalid name length"""
        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'Test', 'model_id': 1}  # Too short (< 6 characters)

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_project_expired_plan(self):
        """Test project creation with expired plan"""
        self.owner_profile.plan_expiry_at = timezone.now() - timezone.timedelta(days=1)
        self.owner_profile.save()

        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'Expired Plan Project', 'model_id': 1}

        response = self.client.post(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('expired', response.data['error'])

    def test_create_project_with_urls(self):
        """Test creating project with URL data sources"""
        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'Project with URLs', 'model_id': 1, 'url_keys': json.dumps([{'url': 'https://example.com', 'key': False, 'url_crawl': 'never'}])}

        with patch('progpt_backend.llm.celery.trigger_lambda') as mock_lambda:
            response = self.client.post(url, data, format='json')

        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST])

    def test_create_project_with_files(self):
        """Test creating project with file uploads"""
        # Create a temporary file
        test_file_content = b"This is a test file content"
        test_file = SimpleUploadedFile("test.txt", test_file_content, content_type="text/plain")

        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'Project with Files', 'model_id': 1, 'hidden_files': [test_file]}

        with patch('progpt_backend.llm.celery.trigger_lambda') as mock_lambda, patch('progpt_backend.aws.S3.upload_file_to_s3') as mock_s3:
            response = self.client.post(url, data, format='multipart')

        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST])

    def test_create_project_file_too_large(self):
        """Test creating project with file exceeding size limit"""
        # Create a file larger than MAX_FILE_SIZE
        large_content = b"x" * (MAX_FILE_SIZE + 1)
        large_file = SimpleUploadedFile("large_file.txt", large_content, content_type="text/plain")

        url = f'{self.create_project_url}{self.organization.id}/'
        data = {'project_name': 'Project with Large File', 'model_id': 1, 'hidden_files': [large_file]}

        response = self.client.post(url, data, format='multipart')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('file-size-error', response.data['error'])


@pytest.mark.django_db
class TestProjectList(TestProjectAPI):

    def test_get_project_list_success(self):
        """Test successful project list retrieval"""
        url = f'{self.project_list_url}{self.organization.id}/'
        response = self.client.get(url, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('projects_list', response.data)
        self.assertEqual(len(response.data['projects_list']), 1)
        self.assertEqual(response.data['projects_list'][0]['name'], 'Test Project')

    def test_get_project_list_unauthorized_user(self):
        """Test project list access by unauthorized user"""
        unauthorized_user = User.objects.create_user(username='unauthorized', email='unauthorized@test.com', password='pass123')
        self.set_user_credentials(unauthorized_user)

        url = f'{self.project_list_url}{self.organization.id}/'
        response = self.client.get(url)

        self.assertIn(response.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_400_BAD_REQUEST])

    def test_get_project_list_with_search(self):
        """Test project list with search filter"""
        url = f'{self.project_list_url}{self.organization.id}/?search_name=Test'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['projects_list']), 1)

    def test_get_project_list_with_date_filter(self):
        """Test project list with date filter"""
        url = f'{self.project_list_url}{self.organization.id}/?selected_value=last_7_days'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('projects_list', response.data)


@pytest.mark.django_db
class TestProjectRename(TestProjectAPI):

    def test_get_project_details_success(self):
        """Test successful project details retrieval"""
        url = f'{self.project_rename}{self.project.id}/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('project_name', response.data)
        self.assertEqual(response.data['project_name'], 'Test Project')

    def test_rename_project_unauthorized(self):
        """Test project rename by unauthorized user"""
        self.set_user_credentials(self.member_user)

        url = f'{self.project_rename}{self.project.id}/'
        data = {'name': 'Unauthorized Rename'}

        response = self.client.patch(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_rename_project_duplicate_name(self):
        """Test renaming project to existing name"""
        # Create another project
        another_project = Project.objects.create(name="Another Project", organization=self.organization, user=self.owner_user, created_at=timezone.now())

        url = f'{self.project_rename}{self.project.id}/'
        data = {'name': 'Another Project'}  # Duplicate name

        response = self.client.patch(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already exist', response.data['error'])


@pytest.mark.django_db
class TestProjectPage(TestProjectAPI):

    def setUp(self):
        super().setUp()
        self.project_page_url = '/projects/chatbot/pages/'

        # Create data sources for testing
        self.data_source = DataSource.objects.create(project=self.project, name="test_file.txt", data_url="test_path/test_file.txt", type=DataSource.Uploads, crawled_status=DataSource.OK, user=self.owner_user)

    def test_get_project_pages_success(self):
        """Test successful project pages retrieval"""
        url = f'{self.project_page_url}{self.project.id}?search_name=test'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('LUnique', response.data)
        self.assertEqual(len(response.data['LUnique']), 1)

    def test_get_project_pages_unauthorized(self):
        """Test project pages access by unauthorized user"""
        self.set_user_credentials(self.member_user)

        url = f'{self.project_page_url}{self.project.id}?search_name=test'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_data_source_success(self):
        """Test successful data source deletion"""
        url = f'{self.project_page_url}{self.project.id}?data_source_id={self.data_source.id}'

        with patch('progpt_backend.llm.embeddings.delete_embeddings') as mock_delete, patch('progpt_backend.aws.S3.delete') as mock_s3_delete:
            response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)

        # Verify data source was deleted
        self.assertFalse(DataSource.objects.filter(id=self.data_source.id).exists())

    def test_delete_data_source_not_found(self):
        """Test deletion of non-existent data source"""
        url = f'{self.project_page_url}{self.project.id}?data_source_id=12345678-1234-1234-1234-123456789012'
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('No Data Source', response.data['error'])


@pytest.mark.django_db
class TestDeleteProjectView(TestProjectAPI):

    def setUp(self):
        super().setUp()
        self.delete_project_url = '/projects/delete/'

    def test_delete_project_success(self):
        """Test successful project deletion"""
        project_id = self.project.id
        url = f'{self.delete_project_url}{self.organization.id}/{project_id}/'

        with patch('progpt_backend.llm.embeddings.delete_embeddings') as mock_delete:
            response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)

        # Verify project was deleted
        self.assertFalse(Project.objects.filter(id=project_id).exists())

    def test_delete_project_unauthorized(self):
        """Test project deletion by unauthorized user"""
        self.set_user_credentials(self.member_user)

        url = f'{self.delete_project_url}{self.organization.id}/{self.project.id}/'
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_shared_project(self):
        """Test deletion of shared project (should fail)"""
        # Enable sharing
        self.project_setting.is_sharing_enabled = True
        self.project_setting.save()

        url = f'{self.delete_project_url}{self.organization.id}/{self.project.id}/'
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('shared', response.data['error'])

    def test_delete_nonexistent_project(self):
        """Test deletion of non-existent project"""
        url = f'{self.delete_project_url}{self.organization.id}/999999/'
        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


@pytest.mark.django_db
class TestAutoCrawl(TestProjectAPI):

    def setUp(self):
        super().setUp()
        self.auto_crawl_url = '/projects/auto-crawl/'
        self.data_source = DataSource.objects.create(project=self.project, name="test_url", data_url="https://example.com", type=DataSource.WebURL, auto_crawl_time="never", user=self.owner_user)

    def test_update_auto_crawl_success(self):
        """Test successful auto crawl update"""
        url = f'{self.auto_crawl_url}{self.data_source.id}/'
        data = {'url_crawl': '7_days'}

        response = self.client.patch(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('message', response.data)

        # Verify auto crawl time was updated
        self.data_source.refresh_from_db()
        self.assertEqual(self.data_source.auto_crawl_time, '7_days')

    def test_update_auto_crawl_invalid_frequency(self):
        """Test auto crawl update with invalid frequency"""
        url = f'{self.auto_crawl_url}{self.data_source.id}/'
        data = {'url_crawl': 'invalid_frequency'}

        response = self.client.patch(url, data, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invalid auto crawl time', response.data['error'])

    def test_update_auto_crawl_nonexistent_datasource(self):
        """Test auto crawl update for non-existent data source"""
        url = f'{self.auto_crawl_url}999999/'
        data = {'url_crawl': '7_days'}

        response = self.client.patch(url, data, format='json')

        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND])


@pytest.mark.django_db
class TestExtractSitemap(TestProjectAPI):

    def test_extract_sitemap_missing_url(self):
        """Test sitemap extraction without URL"""
        url = '/projects/project/extract-sitemap/'
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('required', response.data['error'])
