import mimetypes
import os
import re
import shutil
import json
import base64
import traceback
import psycopg2
import mysql.connector
import pymssql
from cryptography.fernet import Fernet
from mysql.connector import errors as mysql_errors
from psycopg2 import OperationalError, Error as PgError
from django.contrib.auth.models import User
from datetime import datetime, timezone, timedelta
from django.db import transaction
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework import status
from django.conf import settings
from projects.swagger import create_project_view_schema, get_project_view_schema, delete_project_view_schema, project_list_schema, project_rename_schema, project_page_delete_schema, project_page_get_schema, post_project_limit_view_schema, get_extract_sitemap_view_schema, patch_auto_crawl_view_schema
from progpt_backend.custom_permissions import IsMainPlatformUser
from progpt_backend.utils import get_response_messages, log_event, confluence_dataChunk_creation
from accounts.models import Profile, PlansAndFeature, Organization, OrganizationMember, ModelDetails
from progpt_backend.common_langcain_qa import (
    generate_embeddings,
    # delete_embeddings,
    # delete_projects,
)
from projects.serializers import CreateProjectSerializer, PDFProjectSerializer, ProjectNameSerializer, ProjectSerializer, DataSourceModelSerializers, PlanFeaturesAllModelSerializer, ChatBotConfigurationSerializer, ExtractSitemapSerializer, SuperAgentCustomizationSerializer
from projects.models import Project, ProjectSetting, DataSource, EventLog, ProjectMember, ChatBotConfiguration, DataChunkProcess, GoogleDriveToken, MicrosoftToken, BucketData, ProjectMcpBinding
from projects.const import FILE_TYPES, MAX_FILE_SIZE
from projects.utils.s3_data_loader import extract_and_load_from_s3
from progpt_backend.aws import S3
from chatbot.models import ChatConversation
from projects.llm import process_files, generate_url_confluence_embeddings, fetch_and_save_metadata

from progpt_backend.llm.embeddings import delete_embeddings
from progpt_backend.llm.celery import q1_process, trigger_lambda, LambdaEvent
from projects.apis.google_drive import extract_and_load_from_gdrive
from projects.utils.file_validation import FileValidator, create_error_data_instance, send_crawl_status_to_channel_layer
from projects.utils.utils import is_deleting_last_datasource
from bs4 import BeautifulSoup
import requests
from .onedrive import check, refresh_microsoft_token
import logging
import boto3
from super_admin.models import SuperAgentMap


logger = logging.getLogger(__name__)
MESSAGES = get_response_messages()
s3_instance = S3()

encrypt_key = settings.ENCRYPTION_KEY
cipher = Fernet(encrypt_key.encode())


class CreateProjectView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @get_project_view_schema
    def get(self, request, organization_id):
        try:
            org_instance = Organization.objects.get(id=organization_id)
            user_instance = User.objects.get(email=request.user.email)
            bill_instance = Profile.objects.get(id=org_instance.owner)
            if bill_instance.plan_expiry_at:
                if bill_instance.plan_expiry_at < datetime.now(timezone.utc):
                    bill_instance.is_plan_expired = True
                    bill_instance.save()
            billing_screen = bill_instance.subscription

            model_ids = [int(key) for key, value in org_instance.model_status.items() if value == 'enabled']
            if not model_ids:
                return Response(
                    {'error': 'Model not found, please contact admin to buy model'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            model_list = [{'model_id': model.id, 'model_name': model.name, 'model_provider': model.provider} for model in ModelDetails.objects.filter(id__in=model_ids)]
            # sub_text = []
            # price = []
            # if billing_screen == True:
            #     bill_instance.no_of_projects = int(bill_instance.no_of_projects) + 1
            #     plan = bill_instance.subscription
            #     plan_instance = PlansAndFeature.objects.get(plan=plan)
            #     bool_attach = plan_instance.can_show_attachments
            #     free_features = ''
            #     plans = ''
            # else:
            #     bool_attach = False
            #     plan_instance = PlansAndFeature.objects.all()
            #     for data in plan_instance:
            #         sub_text.append(data.sub_text)
            #         price.append(data.price)
            #         if data.plan == 'free':
            #             free_features = data.plan_data_message

            plan = bill_instance.subscription
            if not plan:
                return Response({'error': 'Plan not found'}, status=status.HTTP_404_NOT_FOUND)
            # plan_instance = PlansAndFeature.objects.get(id=plan.id)
            # plan_serializer = PlanFeaturesAllModelSerializer(plan_instance)
            context = {
                'billing': billing_screen.plan_name.name,
                'bool_value': plan.can_show_attachments,
                'model_list': model_list,
            }
            return Response(context, status=status.HTTP_200_OK)
        except Exception as e:
            print(traceback.format_exc())
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def update_project_id_in_temp_project(self, project_instance, temp_project_id):
        try:
            temp_projects = GoogleDriveToken.objects.filter(temp_project_id=temp_project_id)
            for temp_project in temp_projects:
                temp_project.project_id = project_instance
                temp_project.temp_project_id = None
                temp_project.save(update_fields=["project_id", "temp_project_id"])
        except GoogleDriveToken.DoesNotExist:
            # Optional: log or handle the case where temp project wasn't found
            pass

    def update_project_id_in_temp_project_onedrive(self, project_instance, temp_project_id):
        try:
            temp_projects = MicrosoftToken.objects.filter(temp_project_id=temp_project_id)
            for temp_project in temp_projects:
                temp_project.project_id = project_instance
                temp_project.temp_project_id = None
                temp_project.save(update_fields=["project_id", "temp_project_id"])
        except GoogleDriveToken.DoesNotExist:
            # Optional: log or handle the case where temp project wasn't found
            pass

    def save_custom_persona(self, project_setting_instance, model_id, custom_persona=None, custom_persona_type=None):
        """
        Helper function to save project settings including custom persona

        Args:
            project_instance (Project): Project model instance
            model_id (int): Model ID for QA and combined model
            custom_persona (str, optional): Custom persona text
        """

        project_setting_instance.custom_persona = custom_persona
        project_setting_instance.custom_persona_type = custom_persona_type

        project_setting_instance.save()
        return project_setting_instance

    @create_project_view_schema
    def post(self, request, organization_id):
        try:
            is_user_authorized = OrganizationMember.objects.filter(
                organization_id=organization_id,
                user_id=request.user.profile.id,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {'error': 'You do not have permission to create an agent'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            model_id = request.data.get('model_id', '')
            if not model_id:
                return Response(
                    {'error': 'Please provide correct model Id'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            organization_instance = Organization.objects.get(id=organization_id)
            profile_instance = Profile.objects.get(id=organization_instance.owner)
            user_instance = profile_instance.user

            data = request.data
            url_keys = request.data.get('url_keys', '[]')
            space_keys_json = request.data.get('space_keys_json', '[]')
            database_details = request.data.get('database_details', '[]')
            custom_persona = request.data.get('custom_persona', None)
            custom_persona_type = request.data.get('custom_persona_type', None)
            valid_url_list = []
            sitemap_key = request.data.get('sitemap_key', '[]')
            aws_keys = request.data.get('aws_keys', '[]')
            one_drive_keys = request.data.get('one_drive_keys', '[]')
            google_drive_keys = request.data.get('googleDriveFiles', '[]')
            temp_project_id = request.data.get('temp_project_id', '')
            temp_project_id_onedrive = request.data.get('temp_project_id_onedrive', '')
            try:
                url_keys = json.loads(url_keys)
                for url in url_keys:
                    url = url['url']
                    if url:
                        valid_url_list.append(url)
            except Exception as e:
                return Response({'error': e.__str__()}, status=status.HTTP_400_BAD_REQUEST)

            try:
                space_keys_json = json.loads(space_keys_json)

            except Exception as e:
                return Response({'error': e.__str__()}, status=status.HTTP_400_BAD_REQUEST)

            try:
                sitemap_key = json.loads(sitemap_key)

            except Exception as e:
                return Response({'error': e.__str__()}, status=status.HTTP_400_BAD_REQUEST)

            # Processing database details
            try:
                database_details = json.loads(database_details)
            except Exception as e:
                return Response({'error': e.__str__()}, status=status.HTTP_400_BAD_REQUEST)
            try:
                aws_keys = json.loads(aws_keys)
            except Exception as e:
                return Response({'error': e.__str__()}, status=status.HTTP_400_BAD_REQUEST)
            try:
                one_drive_keys = json.loads(one_drive_keys)
            except Exception as e:
                return Response({'error': e.__str__()}, status=status.HTTP_400_BAD_REQUEST)

            try:
                google_drive_keys = json.loads(google_drive_keys)
            except Exception as e:
                return Response({'error': e.__str__()}, status=status.HTTP_400_BAD_REQUEST)

            serializer = CreateProjectSerializer(data=data)
            if serializer.is_valid():
                project_name = serializer.validated_data.get('project_name')
                is_public = serializer.validated_data.get('is_public', True)
            else:
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            email = user_instance.email
            bill_instance = Profile.objects.get(user=user_instance)
            if not bill_instance.plan_expiry_at:
                return Response({'error': 'Please select a plan'}, status=status.HTTP_400_BAD_REQUEST)
            if bill_instance.plan_expiry_at < datetime.now(timezone.utc):
                bill_instance.is_plan_expired = True
                bill_instance.save()
            plan = bill_instance.subscription

            access_checks = [
                # Custom persona type checks
                (custom_persona_type == ProjectSetting.PersonaCategory.CUSTOM, plan.can_access_custom_persona, 'custom persona'),
                (custom_persona_type == ProjectSetting.PersonaCategory.SUPPORT_AGENT, plan.can_access_support_agent, 'support agent'),
                (custom_persona_type == ProjectSetting.PersonaCategory.SALES_ASSISTANT, plan.can_access_sales_assistant, 'sales assistant'),
                (custom_persona_type == ProjectSetting.PersonaCategory.ONBOARDING_GUIDE, plan.can_access_onboarding_guide, 'onboarding guide.'),
                (custom_persona_type == ProjectSetting.PersonaCategory.LEARNING_COACH, plan.can_access_learning_coach_tutor, 'learning coach'),
                (custom_persona_type == ProjectSetting.PersonaCategory.HR_ASSISTANT, plan.can_access_hr_assistant, 'HR assistant'),
                (custom_persona_type == ProjectSetting.PersonaCategory.RECEPTIONIST, plan.can_access_receptionist_front_desk_agent, 'receptionist'),
                (custom_persona_type == ProjectSetting.PersonaCategory.EVENT_ASSISTENT, plan.can_access_event_assistant, 'event assistant'),
                (custom_persona_type == ProjectSetting.PersonaCategory.PRODUCT_EXPERT, plan.can_access_product_expert, 'product expert'),
                (custom_persona_type == ProjectSetting.PersonaCategory.FEEDBACK_COLLECTOR, plan.can_access_feedback_collector, 'feedback collector'),
                # Feature access checks
                (url_keys, profile_instance.subscription.can_access_url, 'URL'),
                (space_keys_json, profile_instance.subscription.can_access_confluence, 'confluence'),
                (sitemap_key, profile_instance.subscription.can_access_sitemap, 'sitemap'),
                (aws_keys, profile_instance.subscription.can_access_amazon_s3, 'Amazon S3'),
                (one_drive_keys, profile_instance.subscription.can_access_one_drive, 'OneDrive'),
                (google_drive_keys, profile_instance.subscription.can_access_google_drive, 'Google Drive'),
                (data.get('hidden_files'), profile_instance.subscription.can_access_files, 'document'),
            ]

            for condition, access_attr, feature in access_checks:
                if condition and not access_attr:
                    return Response({'error': f"Your plan does not have access to {feature} features."}, status=status.HTTP_403_FORBIDDEN)

            if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and plan.plan_name.name == 'free':

                response_data = {'error': MESSAGES['plan-expired']}
                return Response(response_data, status=status.HTTP_400_BAD_REQUEST)

            elif bill_instance.is_plan_expired:
                response_data = {'error': MESSAGES['plan-expired']}
                return Response(response_data, status=status.HTTP_400_BAD_REQUEST)
            elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
                # pass
                if database_details:
                    return Response({'error': 'Database access is restricted as you have reached the word limit of your plan. Upgrade to continue.'}, status=status.HTTP_400_BAD_REQUEST)
                return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

            # name_show = project_name
            project_name = project_name
            new_name = email + project_name.replace(' ', '_').lower()
            if len(project_name) < 6 or len(project_name) > 50:
                response_data = {'error': MESSAGES['create-agent.agent-length-error']}
                return Response(response_data, status=status.HTTP_400_BAD_REQUEST)

            data_compare = Project.objects.filter(name=project_name, organization=organization_instance)

            if data_compare.exists():
                response_data = {'error': MESSAGES['create-agent.agent-already-exist']}
                return Response(response_data, status=status.HTTP_400_BAD_REQUEST)

            bill_instance.no_of_projects = int(bill_instance.no_of_projects) + 1
            plan = bill_instance.subscription
            # plan_instance = PlansAndFeature.objects.get(name=plan.plan_name.name)
            bool_attach = plan.can_show_attachments
            number_projects = plan.allowed_no_of_projects
            if bill_instance.no_of_projects > int(number_projects):

                response_data = {'error': MESSAGES['create-agent.agent-limit-msg']}
                return Response(response_data, status=status.HTTP_400_BAD_REQUEST)
            request_user = User.objects.get(email=request.user.email)
            try:
                project_instance = Project()
                project_instance.name = project_name
                project_instance.chroma_db_path = ' '
                project_instance.created_at = datetime.now()
                project_instance.organization = organization_instance
                project_instance.user = request_user
                project_instance.is_public = is_public
                data_instances = []
                event_instances = []
                project_instance.save()
                event_instance = EventLog(
                    project=project_instance,
                    event_type='created',
                    message=f'Agent {project_instance.name} was created',
                    created_at=datetime.now(),
                    user=request_user,
                    updated_at=datetime.now(),
                )
                event_instance.save()
                project_instance.save()
                project_setting = ProjectSetting()
                project_setting.qa_model_id = model_id
                project_setting.combined_model_id = model_id
                project_setting.project = project_instance
                project_setting.save()
                if custom_persona:
                    self.save_custom_persona(project_setting_instance=project_setting, model_id=model_id, custom_persona=custom_persona, custom_persona_type=custom_persona_type)

                if temp_project_id:
                    self.update_project_id_in_temp_project(project_instance=project_instance, temp_project_id=temp_project_id)

                if temp_project_id_onedrive:
                    self.update_project_id_in_temp_project_onedrive(project_instance=project_instance, temp_project_id=temp_project_id_onedrive)

                if url_keys:

                    url_keys = url_keys
                    for item in url_keys:
                        url_instance = DataSource(
                            project=project_instance,
                            data_url=item.get('url', ''),
                            name=item.get('url', ''),
                            type=DataSource.WebURL,
                            crawled_status=DataSource.PENDING,
                            is_fetch_attachments_enabled=item.get('key', False),
                            updated_at=datetime.now(),
                            created_at=datetime.now(),
                            auto_crawl_time=item.get("url_crawl", "never"),
                            user=request_user,
                        )
                        url_instance.save()
                        log_event(
                            project=project_instance,
                            event_type=EventLog.ADDED,
                            user=request_user,
                            message=f"URL {item.get('url', '')} has been added",
                        )
                        # q1_process.delay(data_source_id=url_instance.pk, billing_instance_id=bill_instance.pk)
                        trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=url_instance.pk, billing_instance_id=bill_instance.pk)

                if sitemap_key:
                    for item in sitemap_key:
                        if item:
                            sitemap_instance = DataSource(
                                project=project_instance,
                                data_url=item.get('sitemap'),
                                name=item.get('sitemap'),
                                type=DataSource.SiteMap,
                                crawled_status=DataSource.PENDING,
                                is_fetch_attachments_enabled=False,
                                user=request_user,
                                auto_crawl_time=item.get("url_crawl", "never"),
                            )
                            sitemap_instance.save()
                            log_event(
                                project=project_instance,
                                event_type=EventLog.ADDED,
                                user=request_user,
                                message=f"Sitemap {item.get('url', '')} has been added",
                            )
                            sub_urls = item.get("sitemap_urls")
                            if sub_urls:
                                unique_urls = set(sub_urls)
                                DataChunkProcess.objects.bulk_create([DataChunkProcess(data_source=sitemap_instance, data_url=url, name=url, status=DataChunkProcess.PENDING) for url in unique_urls])
                            # q1_process.delay(data_source_id=sitemap_instance.pk, billing_instance_id=bill_instance.pk, sitemap_urls=item.get('sitemap_urls'))
                            trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=sitemap_instance.pk, billing_instance_id=bill_instance.pk, sitemap_urls=item.get('sitemap_urls'))

                if space_keys_json:
                    username = data.get('username')
                    space_keys_json = space_keys_json
                    api_key = data.get('api_key')
                    confluence_url = data.get('confluence_url')

                    if username:
                        confluence_url = confluence_url
                        api_key = api_key
                        space_keys_json = space_keys_json
                        encoded_api_key = base64.b64encode(api_key.encode()).decode('utf-8')
                        for item in space_keys_json:
                            data_instance = DataSource(
                                project=project_instance,
                                data_url=confluence_url,
                                name=item.get('space_key', []),
                                crawled_status=DataSource.PENDING,
                                type=DataSource.Confluence,
                                confluence_username=username,
                                confluence_api_key=encoded_api_key,
                                is_fetch_attachments_enabled=item.get('key', False),
                                updated_at=datetime.now(),
                                created_at=datetime.now(),
                                user=request_user,
                                auto_crawl_time=item.get("url_crawl", "never"),
                            )
                            config = {
                                'confluence_url': confluence_url,
                                'username': username,
                                'api_key': api_key,
                                'space_key': [[item.get('space_key'), item.get('key')]],
                            }
                            data_instance.save()
                            log_event(
                                project=project_instance,
                                event_type=EventLog.ADDED,
                                user=request_user,
                                message=f"confluence {confluence_url} has been added",
                            )

                            data_chunk = confluence_dataChunk_creation(data_src=data_instance, configuration=config)
                            # generate_url_confluence_embeddings.delay(
                            #     input=config,
                            #     project_id=project_instance.id,
                            #     profile_id=bill_instance.pk,
                            #     data_source_id=data_instance.pk,
                            #     user=request.user.email,
                            # )
                            trigger_lambda(event_type=LambdaEvent.Q2, data_source_id=data_instance.pk, chunk_id=data_chunk.pk)
                    else:
                        response_data = {'error': MESSAGES['sign-in.invalid-credentials']}
                        return Response(response_data, status=status.HTTP_400_BAD_REQUEST)

                if database_details:
                    for db_detail in database_details:
                        if not db_detail.get('db_host') or not db_detail.get('db_type'):
                            response_data = {'error': 'Invalid database details provided.'}
                            return Response(response_data, status=status.HTTP_400_BAD_REQUEST)

                        supported_database_types = ['postgres', 'mysql', 'sqlite', 'mssql']
                        db_type = db_detail.get('db_type', '').strip().lower()
                        if db_type not in supported_database_types:
                            project_instance.delete()
                            response_data = {'error': f"Unsupported database type: {db_detail.get('db_type')}"}
                            return Response(response_data, status=status.HTTP_400_BAD_REQUEST)
                        conn = None
                        timeout = 30  # timeout (in seconds). This defines how long to wait for a successful connection to the database server before timing out
                        if db_type.lower() == 'mysql':
                            try:
                                conn = mysql.connector.connect(
                                    host=db_detail.get('db_host', ''),
                                    user=db_detail.get('db_username', ''),
                                    password=db_detail.get('db_password', ''),
                                    database=db_detail.get('db', 'Database'),
                                    port=db_detail.get('db_port', ''),
                                    connection_timeout=timeout,
                                )
                            except mysql_errors.ProgrammingError as e:
                                project_instance.delete()
                                message = ''
                                if 'Unknown database' in str(e):
                                    response_data = {'error': f"Database does not exist: {db_detail.get('db', 'Database')}"}
                                else:
                                    response_data = {'error': 'Wrong username or password for MySQL. Access denied.'}
                                return Response(
                                    response_data,
                                    status=status.HTTP_400_BAD_REQUEST,
                                )
                            except mysql_errors.Error as e:
                                project_instance.delete()
                                response_data = {'error': f'An unexpected MySQL error occurred: {e}'}
                                return Response(
                                    response_data,
                                    status=status.HTTP_400_BAD_REQUEST,
                                )
                        elif db_type.lower() == 'postgres':
                            try:
                                conn = psycopg2.connect(
                                    dbname=db_detail.get('db', 'Database'),
                                    user=db_detail.get('db_username', ''),
                                    password=db_detail.get('db_password', ''),
                                    host=db_detail.get('db_host', ''),
                                    port=db_detail.get('db_port', ''),
                                    connect_timeout=timeout,
                                )
                            except OperationalError as e:
                                project_instance.delete()
                                if 'could not connect to server' in str(e):
                                    msg = 'Wrong host or port for PostgreSQL. Please check your configuration.'
                                    print(msg)

                                    response_data = {'error': msg}
                                    stat = status.HTTP_500_INTERNAL_SERVER_ERROR  # Server issue

                                elif 'does not exist' in str(e):
                                    msg = 'Database not found for PostgreSQL. Please verify the database name.'
                                    print(msg)

                                    response_data = {'error': msg}
                                    stat = status.HTTP_404_NOT_FOUND

                                elif 'password authentication failed' in str(e):
                                    # raise ValueError('Wrong username or password for PostgreSQL. Access denied.')
                                    msg = 'Wrong username or password for PostgreSQL. Access denied.'
                                    print(msg)

                                    response_data = {'error': msg}
                                    stat = status.HTTP_401_UNAUTHORIZED  # Authentication failure

                                else:
                                    msg = f'PostgreSQL connection error: {e}'
                                    print(msg)

                                    response_data = {'error': f'{msg}'}
                                    stat = status.HTTP_400_BAD_REQUEST

                                return Response(
                                    response_data,
                                    status=stat,
                                )

                            except PgError as e:
                                print(f'An unexpected PostgreSQL error occurred: {e}')
                                response_data = {'error': f'An unexpected PostgreSQL error occurred: {e}'}

                                return Response(
                                    response_data,
                                    status=status.HTTP_400_BAD_REQUEST,
                                )
                        elif db_type.lower() == 'mssql':
                            try:
                                conn = pymssql.connect(server=db_detail.get('db_host', ''), user=db_detail.get('db_username', ''), password=db_detail.get('db_password', ''), database=db_detail.get('db', 'Database'), port=db_detail.get('db_port', 1433), login_timeout=timeout)

                            # except pymssql.exceptions.OperationalError as e:
                            except Exception as e:
                                project_instance.delete()
                                response_data = {'error': 'Unable to connect: Adaptive Server is unavailable or does not exist'}

                                return Response(
                                    response_data,
                                    status=status.HTTP_400_BAD_REQUEST,
                                )

                        db_instance = DataSource(
                            project=project_instance,
                            data_url=db_detail.get('db', 'Database'),
                            name=db_detail.get('db', 'Database'),
                            type=DataSource.Database,
                            db_host=db_detail.get('db_host', ''),
                            db_password=cipher.encrypt(db_detail.get('db_password', '').encode()).decode(),
                            db_port=db_detail.get('db_port', ''),
                            db_username=db_detail.get('db_username', ''),
                            db_type=db_type,
                            crawled_status=DataSource.PENDING,
                            updated_at=datetime.now(),
                            created_at=datetime.now(),
                            user=request_user,
                        )
                        db_instance.save()
                        fetch_and_save_metadata(db_instance, conn)
                        config = None
                        generate_url_confluence_embeddings.delay(
                            input=config,
                            project_id=project_instance.id,
                            profile_id=bill_instance.pk,
                            data_source_id=db_instance.pk,
                            user=request.user.email,
                        )
                        # will add database_generate_embeddings function here to create embeddings in database.
                if data.get('hidden_files'):
                    serializer_pdf = PDFProjectSerializer(data=request.data)
                    if serializer_pdf.is_valid():
                        files = serializer_pdf.validated_data.get('hidden_files')
                    else:
                        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

                    if files:
                        processing_option = 'keep'
                        project_instance.save()
                        project_id = project_instance.id
                        folder_name = str(project_id)
                        base_dir = os.path.join(settings.MEDIA_ROOT, str(project_id))
                        if not os.path.exists(base_dir):
                            os.makedirs(base_dir)

                        processed_files = []
                        corrupt_files = []
                        password_protected_files = []
                        for file in files:
                            file_path = os.path.join(base_dir, file.name)
                            if file.size > MAX_FILE_SIZE:
                                response_data = {'error': MESSAGES['create-project.file-size-error']}
                                return Response(
                                    response_data,
                                    status=status.HTTP_400_BAD_REQUEST,
                                )
                            else:
                                try:
                                    with open(file_path, 'wb+') as destination:
                                        for chunk in file.chunks():
                                            destination.write(chunk)

                                    # Validate file for corruption and password protection
                                    validation_result = FileValidator.validate_file(file_path, file.name)

                                    if validation_result['is_corrupt']:
                                        error_message = "Unable to process the file"
                                        data_instance = create_error_data_instance(file.name, project_instance, request_user, error_message, "files")
                                        data_instance.save()
                                        log_event(
                                            project=project_instance,
                                            event_type=EventLog.ADDED,
                                            user=request_user,
                                            message=f"File {file.name} has been added",
                                        )
                                        send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
                                        continue

                                    if validation_result['is_password_protected']:
                                        error_message = "Unable to read protected file"
                                        data_instance = create_error_data_instance(file.name, project_instance, request_user, error_message, "files")
                                        data_instance.save()
                                        log_event(
                                            project=project_instance,
                                            event_type=EventLog.ADDED,
                                            user=request_user,
                                            message=f"File {file.name} has been added",
                                        )
                                        send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
                                        continue

                                    file.seek(0)
                                    data_instance = DataSource(
                                        project=project_instance,
                                        name=file.name,
                                        data_url=f'{project_instance.id}/{file.name}',
                                        crawled_status=DataSource.PENDING,
                                        type=DataSource.Uploads,
                                        updated_at=datetime.now(),
                                        created_at=datetime.now(),
                                        user=request_user,
                                    )
                                    data_instance.save()
                                    log_event(
                                        project=project_instance,
                                        event_type=EventLog.ADDED,
                                        user=request_user,
                                        message=f"File {file.name} has been added",
                                    )
                                    folder_name = str(project_instance.id)
                                    # Uploading files to s3 and running an asynchronous crawl function
                                    s3_instance.upload_file_to_s3(file, str(file.name), f'projects/{folder_name}')

                                    # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                                    trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                                    processed_files.append(file.name)

                                except Exception as e:
                                    traceback.print_exc()
                                    print(e)
                                    # Clean up file if it exists
                                    if os.path.exists(file_path):
                                        os.remove(file_path)

                                    response_data = {'error': f"Error processing file {file.name}: {str(e)}"}
                                    return Response(
                                        response_data,
                                        status=status.HTTP_400_BAD_REQUEST,
                                    )
                        project_instance.data_retention = processing_option
                        project_instance.save()
                        request.session['Upload_success'] = MESSAGES['success.agent-created-success']

                    else:
                        pass

                if aws_keys:
                    try:
                        extract_and_load_from_s3(aws_keys_list=aws_keys, project_instance=project_instance, request_user=request_user, bill_instance=bill_instance)
                    except Exception as e:
                        traceback.print_exc()
                        response_data = {'error': str(e)}
                        return Response(
                            response_data,
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                if google_drive_keys:
                    extract_and_load_from_gdrive(files_by_email=google_drive_keys, request_user=request_user, project_instance=project_instance, bill_instance=bill_instance)

                if one_drive_keys:
                    file_ids = one_drive_keys
                    total_files = sum(len(files) for files in file_ids.values() if isinstance(files, list))
                    if total_files > 10:
                        return Response({"error": "Maximum of 10 files can be processed at once for OneDrive."}, status=status.HTTP_400_BAD_REQUEST)

                    plan = bill_instance.subscription
                    file_upload_loader_msg = MESSAGES['setting.files-loader']
                    plan_expired = (plan.plan_name.name == 'free' and datetime.now(timezone.utc) > bill_instance.plan_expiry_at) or bill_instance.is_plan_expired
                    if plan_expired is True:
                        request.session['Expired'] = MESSAGES['plan-expired']
                        file_error = request.session.pop('Expired', None)
                        context = {
                            'error': file_error,
                            'project': project_instance.id,
                            'file_upload_loader_msg': file_upload_loader_msg,
                        }
                        return Response(context, status=status.HTTP_400_BAD_REQUEST)
                    elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
                        return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)
                    results = []
                    for email, file_ids in file_ids.items():
                        if not isinstance(file_ids, list):
                            results.append({"email": email, "error": "Value must be a list of file IDs."})
                            continue

                        access_token, error = refresh_microsoft_token(user=request.user, user_email=email, project_id=project_instance)
                        if not access_token:
                            results.append({"email": email, "error": f"Token fetch failed: {error}"})
                            continue
                        file_id = []
                        for file in file_ids:
                            file_id.append(file.get('id'))

                        headers = {"Authorization": f"Bearer {access_token}"}
                        check(request, file_id, headers, results, project_instance, bill_instance)

                bill_instance.save()
                organization_members = OrganizationMember.objects.filter(
                    organization_id=organization_id,
                    role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                    invitation_accepted=True,
                )
                for member in organization_members:
                    ProjectMember.objects.create(
                        project=project_instance,
                        user=member.user,
                        role=(ProjectMember.ORG_OWNER if member.role == OrganizationMember.OWNER else ProjectMember.ORG_ADMIN),
                        invitation_accepted=True,
                        organization_id=organization_id,
                    )

                return Response(
                    {'message': MESSAGES['success.agent-created-success'], 'project_id': project_instance.id},
                    status=status.HTTP_200_OK,
                )
            except Exception as e:
                traceback.print_exc()
                for event_instance in event_instances:
                    event_instance.delete()

                for data_instance in data_instances:
                    data_instance.delete()

                project_instance.delete()
                return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProjectList(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def get_project_list(self, request, project_members=None, projects_id_list=[]):
        try:
            project_list = []
            if not project_members and len(projects_id_list) == 0:
                return []
            if project_members and not projects_id_list:
                projects_id_list = project_members.values_list('project_id', flat=True)
            for project_id in projects_id_list:
                # Get project logo
                try:
                    project_settings = ProjectSetting.objects.get(project_id=project_id)
                    logo_url = project_settings.logo_image_url
                    if logo_url:
                        s3_logo_url = s3_instance.presigned_url(logo_url, 'projects', '', '')
                    else:
                        s3_logo_url = None
                except ProjectSetting.DoesNotExist:
                    s3_logo_url = None
                chat_count = ChatConversation.objects.filter(project_id=project_id).count()
                data_source_count = DataSource.objects.filter(project_id=project_id).count()
                project_members_count = ProjectMember.objects.filter(project_id=project_id, invitation_accepted=True).count()
                project_instance = Project.objects.get(id=project_id)
                project_role = ProjectMember.objects.filter(project_id=project_id, user=request.user.profile, invitation_accepted=True).first().role
                if project_role in (ProjectMember.ORG_OWNER, ProjectMember.ORG_ADMIN):
                    project_role = 'org owner' if project_role == ProjectMember.ORG_OWNER else 'org admin'

                project_list.append(
                    {
                        'id': project_id,
                        'name': project_instance.name,
                        'updated_at': project_instance.updated_at,
                        'logo': s3_logo_url,
                        'total_queries': chat_count,
                        'found_items': data_source_count,
                        'project_members_count': project_members_count,
                        'role': project_role,
                        'is_public': project_instance.is_public,
                        'type': project_settings.custom_persona_type,
                        'is_marketplace_agent': getattr(project_instance, 'is_sa_agent', False),
                    }
                )
            return project_list
        except Exception as e:
            raise e

    @project_list_schema
    def get(self, request, organization_id):
        try:

            org_id = organization_id
            org_member_id = request.query_params.get('member_id', '')

            project_members = None
            is_user_exists = OrganizationMember.objects.filter(
                organization__id=org_id,
                user=request.user.profile,
            )
            if not is_user_exists:
                return Response(
                    {
                        'error': 'You do not have permission to access this organization',
                        'detail': 'User is not a member of the requested organization',
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            if org_member_id:
                is_user_authorized = OrganizationMember.objects.filter(
                    organization_id=org_id,
                    user=request.user.profile,
                    role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                    invitation_accepted=True,
                ).exists()
                if not is_user_authorized:
                    return Response(
                        {
                            'error': 'You do not have permission to access this organization',
                            'detail': 'User is not a member of the requested organization',
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

                organization_member = OrganizationMember.objects.get(id=org_member_id, invitation_accepted=True)

                project_members = ProjectMember.objects.filter(
                    organization=org_id,
                    email=organization_member.email,
                ).order_by('-assigned_at')
                unassigned_projects = Project.objects.filter(
                    organization=org_id,
                ).exclude(id__in=project_members.values_list('project_id', flat=True))
                projects_list = []
                for project_member in project_members:
                    project_settings = ProjectSetting.objects.get(project_id=project_member.project_id)
                    if project_settings.logo_image_url:
                        s3_logo_url = s3_instance.presigned_url(project_settings.logo_image_url, 'projects', '', '')
                    else:
                        s3_logo_url = None
                    projects_list.append(
                        {
                            'project_member_id': project_member.id,
                            'id': project_member.project.id,
                            'name': project_member.project.name,
                            'role': project_member.role,
                            'request_accepted': project_member.invitation_accepted,
                            'logo_image_url': s3_logo_url,
                        }
                    )
                unassigned_project_list = []
                for project in unassigned_projects:
                    try:
                        project_settings = ProjectSetting.objects.get(project_id=project.id)
                        if project_settings.logo_image_url:
                            s3_logo_url = s3_instance.presigned_url(project_settings.logo_image_url, 'projects', '', '')
                        else:
                            s3_logo_url = None
                    except Exception as e:
                        s3_logo_url = None
                        pass
                    unassigned_project_list.append(
                        {
                            'id': project.id,
                            'name': project.name,
                            'created_at': project.created_at,
                            'logo_image_url': s3_logo_url,
                        }
                    )

                return Response(
                    {
                        'projects_list': projects_list,
                        'unassigned_projects': unassigned_project_list,
                        'organization_id': org_id,
                        'member_id': org_member_id,
                    },
                    status=status.HTTP_200_OK,
                )

            else:
                filter_option = request.query_params.get('selected_value', '')
                search_query = request.query_params.get('search_name', '')

                project_members = ProjectMember.objects.filter(
                    organization_id=org_id,
                    user=request.user.profile,
                    invitation_accepted=True,
                    project__name__icontains=search_query,
                ).order_by('-assigned_at')

                if filter_option == 'last_15_days':
                    project_members = project_members.filter(project__created_at__gte=datetime.now() - timedelta(days=15))
                elif filter_option == 'last_7_days':
                    project_members = project_members.filter(project__created_at__gte=datetime.now() - timedelta(days=7))
                elif filter_option == 'last_month':
                    project_members = project_members.filter(project__created_at__gte=datetime.now() - timedelta(days=30))
                elif filter_option == 'last_3_months':
                    project_members = project_members.filter(project__created_at__gte=datetime.now() - timedelta(days=90))

                return Response(
                    {
                        'projects_list': self.get_project_list(request=request, project_members=project_members),
                        'filter': filter_option,
                        'billing': {'plan_name': (request.user.profile.subscription.plan_name.name if request.user.profile.subscription else '')},
                        'MEDIA_URL': settings.MEDIA_URL,
                    },
                    status=status.HTTP_200_OK,
                )
        except Exception as e:
            print(traceback.format_exc())
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProjectRename(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @project_rename_schema
    def patch(self, request, id):
        request_user = User.objects.get(email=request.user.email)
        project_instance = Project.objects.get(id=id, is_active=True)
        is_project_member = ProjectMember.objects.filter(
            project=project_instance,
            user=request.user.profile,
            role__in=[
                ProjectMember.ORG_OWNER,
                ProjectMember.ORG_ADMIN,
                ProjectMember.PROJECT_ADMIN,
            ],
            invitation_accepted=True,
        ).exists()
        if not is_project_member:
            return Response({'error': MESSAGES['error.agent.access_denied']}, status=status.HTTP_403_FORBIDDEN)

        if project_instance.is_sa_agent:
            try:
                super_agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)
                settings_instance = super_agent_map.custom_settings

                data = request.data
                names_list = Project.objects.filter(organization=project_instance.organization).values_list('name', flat=True)
                serializer = SuperAgentCustomizationSerializer(settings_instance, data=data, partial=True)
                if serializer.is_valid():
                    new_name = data.get('name')
                    if new_name and new_name in names_list:
                        return Response(
                            {'error': MESSAGES['create-agent.agent-already-exist']},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    settings_instance.alias_name = new_name if new_name else settings_instance.alias_name
                    settings_instance.save()

                    return Response(
                        {'message': MESSAGES['setting.agent-renamed-message']},
                        status=status.HTTP_200_OK,
                    )

            except SuperAgentMap.DoesNotExist:
                return Response(
                    {'message': 'You do not added the agent or don\'t have permission to access it'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            except Exception as e:
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        data = request.data
        names_list = Project.objects.filter(organization=project_instance.organization).values_list('name', flat=True)
        serializer = ProjectSerializer(project_instance, data=data, partial=True)
        if serializer.is_valid():
            new_name = data.get('name')
            custom_persona_type = data.get('custom_persona_type')
            custom_persona = data.get('custom_persona')

            # Check name duplication if name is provided
            if new_name and new_name in names_list:
                return Response(
                    {'error': MESSAGES['create-agent.agent-already-exist']},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Save project fields (name, is_public, etc.)
            serializer.save()

            # Handle custom persona separately
            if custom_persona_type:
                project_setting_instance = ProjectSetting.objects.get(project=project_instance)
                project_setting_instance.custom_persona_type = custom_persona_type
                project_setting_instance.custom_persona = custom_persona
                project_setting_instance.save()

            log_event(
                project=project_instance,
                event_type=EventLog.RENAMED,
                user=request_user,
                message=f'{project_instance.name} has been updated',
            )
            return Response(
                {'message': MESSAGES['setting.agent-renamed-message']},
                status=status.HTTP_200_OK,
            )
        else:
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    def get(self, request, id):
        try:
            project_instance = Project.objects.get(id=id)
            project_setting_instance = ProjectSetting.objects.get(project=project_instance)

            try:
                project_member = ProjectMember.objects.filter(
                    project=project_instance,
                    user=request.user.profile,
                    invitation_accepted=True,
                )
                is_project_member = project_member.exists()
                if not is_project_member:
                    return Response({'error': MESSAGES['error.agent.access_denied']}, status=status.HTTP_403_FORBIDDEN)
                data_instance = DataSource.objects.filter(project_id=id).first()
                if data_instance and data_instance.type == 'database':
                    is_knowledge_db = True
                else:
                    is_knowledge_db = False

                # Check if any MCP server is enabled for this project
                mcp_enabled = ProjectMcpBinding.objects.filter(project_id=id, is_enabled=True).exists()

            except Exception as e:
                is_knowledge_db = False
            return Response(
                {
                    'project_name': project_instance.name,
                    'is_database_connection': is_knowledge_db,
                    'have_datasources': bool(data_instance) or mcp_enabled,
                    'custom_persona_type': project_setting_instance.custom_persona_type if project_setting_instance.custom_persona_type else None,
                    'custom_persona': project_setting_instance.custom_persona if project_setting_instance.custom_persona else None,
                    'role': project_member.first().role if is_project_member else None,
                    'is_public': project_instance.is_public,
                    'type': project_setting_instance.custom_persona_type,
                    'is_super_agent': project_instance.is_sa_agent,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProjectPage(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @project_page_get_schema
    def get(self, request, id):
        try:
            is_user_authorized = ProjectMember.objects.filter(
                project_id=id,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.ORG_OWNER,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()
            if not is_user_authorized:
                return Response(
                    {'error': MESSAGES['error.agent_not_allowed']},
                    status=status.HTTP_403_FORBIDDEN,
                )
            project_id = id
            filter_by_name = request.query_params.get('search_name', '')
            types_param = request.query_params.get('types', '')
            if not filter_by_name and not types_param:
                return Response({'title': 'Pages', 'LUnique': [], 'project_id': project_id}, status=status.HTTP_200_OK)
            ALLOWED_TYPES = ','.join([DataSource.Uploads, DataSource.WebURL, DataSource.Confluence, DataSource.Database])
            project_data_sources = DataSource.objects.filter(project_id=project_id, name__icontains=filter_by_name)

            if types_param and types_param != 'all':
                project_data_sources = project_data_sources.filter(type__in=types_param.split(','))

            serializer = DataSourceModelSerializers(project_data_sources, many=True)

            response_data = []
            for data_source in serializer.data:
                if data_source.get('is_deleted') is True:
                    continue
                data_sources_crawled = data_source.get(
                    'crawled_status',
                )
                if data_sources_crawled.lower() == 'true':
                    data_sources_crawled = 'ok'
                elif data_sources_crawled.lower() == 'false':
                    data_sources_crawled = 'error'
                if data_source.get('type') == DataSource.Uploads:
                    mime_type, _ = mimetypes.guess_type(data_source.get('name'))
                    path = s3_instance.presigned_url(data_source.get('data_url'), 'projects', 'inline', mime_type)
                data = {
                    'data_source_id': data_source.get('id'),
                    'name': data_source.get('name'),
                    'path': (path if data_source.get('type') == DataSource.Uploads else data_source.get('data_url')),
                    'type': data_source.get('type'),
                    'updated_date': data_source.get('updated_at'),
                    'created_by': data_source.get('user'),
                    'crawl': data_sources_crawled,
                    'index': 'ok',
                    'confluence_username': data_source.get('confluence_username'),
                    'confluence_api_key': data_source.get('confluence_api_key'),
                    'is_fetch_attachments_enabled': data_source.get('is_fetch_attachments_enabled'),
                    "auto_crawl_time": data_source.get('auto_crawl_time', 'never'),
                    'error_message': data_source.get('error_message', ''),
                }
                response_data.append(data)

            # sort response wrt time
            response_data.sort(key=lambda x: x['updated_date'], reverse=True)
            return Response(
                {
                    'title': 'Pages',
                    'LUnique': response_data,
                    'project_id': project_id,
                    # 'checkbox_unchecked':MESSAGES.get('pages.checkbox-unchecked'),
                    # 'delete_success':MESSAGES.get('success.pages-delete-success'),
                    # 'recrawl_success':MESSAGES.get('success.pages-recrawl-success'),
                    # 'recrawl_msg':MESSAGES.get('pages.re-crawl-msg'),
                    # 'deleted_data':MESSAGES.get('deleting-item-msg')
                },
                status=status.HTTP_200_OK,
            )
        except DataSource.DoesNotExist:
            return Response({'error': MESSAGES['error.agent_not_found']}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @project_page_delete_schema
    def delete(self, request, id):
        try:
            project_id = id
            project_instance = Project.objects.get(id=project_id)
            data_source_id = request.query_params.get('data_source_id')

            # Get specific data source instance if data_source_id is provided
            if data_source_id:
                try:
                    data_source_instance = DataSource.objects.get(id=data_source_id, project=project_instance)
                except Exception as e:
                    # Check if data_source_id is actually a bucket_id
                    data_source_instance = DataSource.objects.filter(project=project_instance, bucket_data_id=data_source_id).first()
                    if not data_source_instance:
                        return Response(
                            {'error': 'No Data Source'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
            else:
                # Get first data source if no specific ID provided
                data_source_instance = DataSource.objects.filter(project=project_instance).first()
                if not data_source_instance:
                    return Response(
                        {'error': 'No Data Source'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            # Check if datasource type is aws_s3 and handle bucket deletion
            if data_source_instance.type == DataSource.AWS_S3 and data_source_instance.bucket_data:
                bucket_instance = data_source_instance.bucket_data
                request_user = User.objects.get(email=request.user.email)

                # Get all data sources associated with this bucket
                bucket_data_sources = DataSource.objects.filter(bucket_data=bucket_instance, project=project_instance)

                # Delete all data sources associated with the bucket
                for ds_instance in bucket_data_sources:
                    delete_embeddings(source_instance=ds_instance)
                    log_event(
                        project=project_instance,
                        event_type=EventLog.DELETED,
                        user=request_user,
                        message=f'{ds_instance.name} has been deleted from bucket {bucket_instance.bucket_name}',
                    )
                    ds_instance.delete()

                # Delete the bucket
                bucket_instance.delete()
                log_event(
                    project=project_instance,
                    event_type=EventLog.DELETED,
                    user=request_user,
                    message=f'Bucket {bucket_instance.bucket_name} and all associated data sources have been deleted',
                )

                return Response(
                    {'message': 'Bucket and all associated data sources deleted successfully'},
                    status=status.HTTP_200_OK,
                )

            # Handle individual data source deletion
            serializer = DataSourceModelSerializers(data_source_instance)
            data_source = serializer.data

            if data_source.get('type') == DataSource.Uploads:
                file_path = os.path.join(settings.MEDIA_ROOT, f'{str(id)}/{data_source_instance.name}')
                delete_embeddings(source_instance=data_source_instance)
                folder_name = str(project_instance.id)
                s3_instance.delete(data_source_instance.name, f'projects/{folder_name}')
                if os.path.exists(file_path):
                    os.remove(file_path)

            elif data_source.get('type') == DataSource.Confluence:
                to_delete = data_source_instance.data_url
                # delete_embeddings(to_delete, str(data_source_instance.project), data_source_instance.id)
                delete_embeddings(source_instance=data_source_instance)

            elif data_source.get('type') in [DataSource.WebURL, DataSource.SiteMap]:
                # delete_embeddings(
                #     data_source_instance.data_url,
                #     str(data_source_instance.project),
                #     data_source_instance.id,
                # )
                delete_embeddings(source_instance=data_source_instance)

            if data_source.get('type') in [DataSource.OneDrive, DataSource.GoogleDrive]:
                file_path = data_source_instance.data_url
                delete_embeddings(source_instance=data_source_instance)
                if os.path.exists(file_path):
                    os.remove(file_path)

            # EventLog.objects.create(
            #     data_source=data_source_instance,
            #     project=data_source_instance.project,
            #     event_type=EventLog.DELETED,
            #     created_at=datetime.now(),
            #     updated_at=datetime.now(),
            # )
            request_user = User.objects.get(email=request.user.email)
            log_event(
                project=project_instance,
                event_type=EventLog.DELETED,
                user=request_user,
                message=f'{data_source_instance.name} has been deleted',
            )
            data_source_instance.delete()
            # if data_source.get('type')=='uploads':
            #     value = data_source_instance.data_url
            #     delete_embeddings(value, str(data_source_instance.project))

            #     file_path=data_source.get('data_url')

            #     # !if hard delete
            #     if os.path.exists(file_path):
            #         try:
            #             os.remove(file_path)
            #             print({'message': 'File deleted successfully.'})
            #         except Exception as e:
            #             print({'detail': f'Error deleting file: {str(e)}'})

            # elif data_source.get('type')=='confluence':
            #     to_delete=f'{data_source_instance.data_url}/spaces/{data_source_instance.name}'
            #     delete_confluence_embeddings(to_delete, str(data_source_instance.project), str(data_source_instance.project))

            # elif data_source.get('type')=='webUrl':
            #     delete_urls_embeddings(data_source_instance.data_url, str(data_source_instance.project), str(data_source_instance.project))

            return Response(
                {'message': MESSAGES.get('success.pages-delete-success')},
                status=status.HTTP_200_OK,
            )

        except Project.DoesNotExist:
            return Response(
                {'error': MESSAGES["error.agent_not_exist"]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'message': MESSAGES['chatbot.agent_setting_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class DeleteProjectView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @transaction.atomic
    def delete_org_sa(self, organization, project):
        try:
            agent_map = SuperAgentMap.objects.filter(agent=project, assigned_orgs=organization).order_by('-assigned_at').first()

            if not agent_map:
                return Response({'error': 'Agent not assigned to this organization'}, status=status.HTTP_404_NOT_FOUND)

            super_agent_customization = agent_map.custom_settings

            if super_agent_customization:
                is_chat_shared = super_agent_customization.is_sharing_enabled
                is_embedded_shared = super_agent_customization.is_embedded_enabled

                if is_chat_shared or is_embedded_shared:
                    return Response(
                        {'error': 'Cannot delete agent that is currently being shared via link or Embedded'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                super_agent_customization.delete()

            # Delete ProjectMembers for this agent and organization
            ProjectMember.objects.filter(project=project, organization=organization).delete()

            agent_map.delete()

            return Response({'message': 'Super agent removed from organization successfully'}, status=status.HTTP_200_OK)

        except AttributeError as e:
            return Response({'error': f'Invalid super agent configuration: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            return Response({'error': f'Error deleting super agent: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @delete_project_view_schema
    @transaction.atomic
    def delete(self, request, org_id, id):
        try:
            project = Project.objects.get(id=id)
            organization = Organization.objects.get(id=org_id)

            is_user_authorized = OrganizationMember.objects.filter(
                organization=organization,
                user=request.user.profile,
                role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
                invitation_accepted=True,
            ).exists()

            if not is_user_authorized:
                return Response(
                    {'error': MESSAGES['error.agent_delete_permission']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if project.is_sa_agent:
                return self.delete_org_sa(organization, project)

            data_sources = DataSource.objects.filter(project=project)
            project_setting_instance = ProjectSetting.objects.get(project=project)
            is_chat_shared = project_setting_instance.is_sharing_enabled
            is_embedded_shared = project_setting_instance.is_embedded_enabled

            if is_chat_shared or is_embedded_shared:
                return Response(
                    {'error': 'Cannot delete agent that is currently being shared via link or Embedded'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            for data_source in data_sources:
                data_source_instance = data_source
                data_type = data_source_instance.type
                if data_type == DataSource.Uploads or data_type == DataSource.OneDrive:

                    # Handle file deletion
                    file_path = data_source_instance.data_url
                    if os.path.exists(file_path):
                        try:
                            os.remove(file_path)
                            print('File deleted successfully: %s', file_path)
                        except Exception as e:
                            print('Error deleting file: %s', str(e))

                data_source.delete()

            # Delete the project embedding
            dir_path = os.path.join(settings.MEDIA_ROOT, str(id))
            if os.path.exists(dir_path):
                shutil.rmtree(dir_path)
            delete_embeddings(source_instance=project)
            project.delete()

            profile_instance = Profile.objects.get(user=request.user)
            profile_instance.no_of_projects = int(profile_instance.no_of_projects) - 1
            profile_instance.save()

            return Response(
                {'message': MESSAGES['succes.agent_deleted']},
                status=status.HTTP_200_OK,
            )
        except Project.DoesNotExist:
            return Response(
                {'error': MESSAGES['error.agent_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            # print('An error occurred: %s', str(e))
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ValidateProjectLimitView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_project_limit_view_schema
    def post(self, request):
        organization_id = request.data.get('organization_id')
        try:

            organization = Organization.objects.get(id=organization_id)
            owner_profile = Profile.objects.get(id=organization.owner)
            subscription_plan = owner_profile.subscription

            if not subscription_plan:
                return Response(
                    {'error': 'Owner does not have an active subscription plan.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Get current and allowed project limits
            current_projects = int(owner_profile.no_of_projects)
            allowed_projects = int(subscription_plan.allowed_no_of_projects)

            if current_projects >= allowed_projects:
                return Response(
                    {'error': MESSAGES["error.agent.limit_exceeded"]},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response({'message': 'Project limit validation passed.'}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ExtractSitemap(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_extract_sitemap_view_schema
    def get(self, request):

        sitemap_url = request.query_params.get("sitemap_url", "")

        if not sitemap_url:
            return Response({"error": "The sitemap URL is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            soup = BeautifulSoup(requests.get(sitemap_url).content, "xml")

            urls = [loc.text for loc in soup.find_all("loc")]

            serializer = ExtractSitemapSerializer({"urls": urls})

            return Response(serializer.data, status=status.HTTP_200_OK)

        except requests.exceptions.RequestException as e:
            return Response({"error": f"Error fetching sitemap: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response({"error": f"Error processing the sitemap: {str(e)}"}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)


class AutoCrawl(APIView):
    """
    Auto Crawl functionality for the specific timings
    """

    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @patch_auto_crawl_view_schema
    def patch(self, request, datasource_id):
        """Update the auto_crawl_time in datasource table
        and add the background job
        """

        crawl_frequency = request.data.get('url_crawl', 'never')
        is_update_auto_crawl = request.data.get('is_update_auto_crawl', False)
        if crawl_frequency not in ['never', '1_days', '7_days', 'every_month', 'every_quarter', 'every_year']:
            return Response({"error": "Invalid auto crawl time"}, status=status.HTTP_400_BAD_REQUEST)

        logger.info(f"Auto crawl time for datasource {datasource_id} updated to {crawl_frequency}")

        def is_uuid(val: str) -> bool:
            import uuid

            try:
                uuid.UUID(str(val))
                return True
            except ValueError:
                return False

        try:
            if is_uuid(datasource_id):
                # UUID → look in BucketData
                bucket = BucketData.objects.get(id=datasource_id)
                bucket.bucket_data_sources.update(
                    auto_crawl_time=crawl_frequency,
                    is_update_auto_crawl=is_update_auto_crawl,
                )
                return Response({"message": "Auto crawl updated for bucket"}, status=status.HTTP_200_OK)

            elif datasource_id.isdigit():
                # Integer → look in DataSource
                datasource = DataSource.objects.get(id=int(datasource_id))
                datasource.auto_crawl_time = crawl_frequency
                datasource.is_update_auto_crawl = is_update_auto_crawl
                datasource.save(update_fields=["auto_crawl_time", "is_update_auto_crawl"])
                return Response({"message": "Auto crawl updated for datasource"}, status=status.HTTP_200_OK)

            else:
                # Neither UUID nor int
                return Response({"error": "Invalid ID format"}, status=status.HTTP_400_BAD_REQUEST)

        except (BucketData.DoesNotExist, DataSource.DoesNotExist):
            return Response({"error": "Datasource not found"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            traceback.print_exc()
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProjectMcpBindingsView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def get(self, request, id):
        try:
            project = Project.objects.get(id=id)

            is_project_member = ProjectMember.objects.filter(
                project=project,
                user=request.user.profile,
                invitation_accepted=True,
            ).exists()

            if not is_project_member:
                return Response({'error': 'You do not have permission to view this agent.'}, status=status.HTTP_403_FORBIDDEN)

            bindings = ProjectMcpBinding.objects.filter(project=project).select_related('mcp_provider')
            data = [{'id': str(binding.id), 'mcp_provider': {'id': binding.mcp_provider.id, 'name': binding.mcp_provider.name, 'host': binding.mcp_provider.host, 'port': binding.mcp_provider.port}, 'connected': binding.is_enabled, 'credentials': binding.credentials} for binding in bindings]

            return Response(data, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Project not found.'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ProjectMcpBindingToggleView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def put(self, request, id, binding_id):
        try:
            project = Project.objects.get(id=id)

            is_project_member = ProjectMember.objects.filter(
                project=project,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_OWNER,
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()

            if not is_project_member:
                return Response({'error': 'You do not have permission to modify this agent.'}, status=status.HTTP_403_FORBIDDEN)

            binding = ProjectMcpBinding.objects.get(id=binding_id, project=project)

            is_enabled = request.data.get('is_enabled')
            credentials = request.data.get('credentials')

            update_fields = []
            if is_enabled is not None:
                binding.is_enabled = is_enabled
                update_fields.append('is_enabled')

            if credentials is not None:
                if binding.mcp_provider.name == 'AWS Cost Explorer':
                    try:
                        access_key = credentials.get('accessToken', '').strip()
                        secret_key = credentials.get('secretToken', '').strip()
                        region = credentials.get('aws_region', 'ap-south-1').strip()

                        if not access_key or not secret_key:
                            return Response({'error': 'Missing access or secret key'}, status=status.HTTP_400_BAD_REQUEST)

                        client = boto3.client('sts', aws_access_key_id=access_key, aws_secret_access_key=secret_key, region_name=region)
                        client.get_caller_identity()
                    except Exception as e:
                        return Response({'error': f'Invalid AWS Credentials: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)

                binding.credentials = credentials
                update_fields.append('credentials')

            if not update_fields:
                return Response({'error': 'Either is_enabled or credentials is required.'}, status=status.HTTP_400_BAD_REQUEST)

            binding.save(update_fields=update_fields)

            return Response({'message': 'MCP binding updated successfully.'}, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Project not found.'}, status=status.HTTP_404_NOT_FOUND)
        except ProjectMcpBinding.DoesNotExist:
            return Response({'error': 'MCP binding not found.'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
