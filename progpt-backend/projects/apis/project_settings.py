import os
import json
import traceback
import base64
import tldextract
from django.contrib.auth.models import User
from datetime import datetime, timezone
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework import status
from django.conf import settings
from django.http import FileResponse, HttpResponse
from chatbot.serializers import ChatConversationSerializer
from projects.swagger import (
    get_project_setting_chatbot_ui_schema,
    patch_project_setting_chatbot_ui_schema,
    delete_background_or_logo_project_setting_chatbot_ui_schema,
    get_project_setting_chatbot_custompersona,
    patch_project_setting_chatbot_custompersona,
    get_project_setting_manage_files_schema,
    delete_project_setting_manage_files_schema,
    get_project_setting_confluence,
    post_project_setting_confluence,
    get_project_setting_manage_confluence_view_schema,
    delete_project_setting_manage_confluence_view_schema,
    post_project_setting_upload_files_schema,
    post_project_setting_url_files_view_schema,
    get_project_setting_url_files_view_schema,
    delete_project_setting_url_files_view_schema,
    get_project_setting_database_view_schema,
    get_project_setting_share_link_view,
    patch_project_setting_share_link_view,
    post_citation_view_schema,
    get_project_setting_chatbot_conversation_schema,
    patch_project_setting_chatbot_conversation_schema,
    get_project_setting_update_qamodel_schema,
    patch_project_setting_update_qamodel_schema,
    get_project_rename_and_update_qamodel_schema,
    patch_project_rename_and_update_qamodel_schema,
    post_project_add_sitemap_urls_schema,
    get_project_setting_aws_s3_schema,
    post_project_setting_aws_s3_schema,
    get_project_setting_prompt_schema,
    post_project_setting_prompt_schema,
    patch_project_setting_prompt_schema,
    delete_project_setting_prompt_schema,
)
from projects.llm import generate_url_confluence_embeddings, process_files
from progpt_backend.utils import get_response_messages, generate_new_file_drive_name, log_event, encrypt_data
from accounts.models import Profile, PlansAndFeature, Organization, ModelDetails
from progpt_backend.llm.embeddings import delete_embeddings
from progpt_backend.utils import confluence_dataChunk_creation
from progpt_backend.aws import S3
from progpt_backend.llm.celery import q1_process, LambdaEvent, trigger_lambda
from progpt_backend.custom_permissions import IsMainPlatformUser
from projects.serializers import (
    ProjectSettingChatbotCustompersonaSerializer,
    ProjectSettingSerializer,
    ProjectSettingChatbotConversationSerializer,
    ConfluenceProjectSerializer,
    ProjectSettingUploadFilesSerializer,
    URLProjectSerializer,
    CitationViewSerializers,
    ProjectSerializer,
    SitemapProjectSerializer,
    S3ProjectSerializer,
    SuperAgentCustomizationSerializer,
)
from projects.models import Project, ProjectSetting, DataSource, EventLog, ProjectMember, ApiKey, ProjectMcpBinding
from projects.const import FILE_TYPES, MAX_FILE_SIZE
from chatbot.models import ChatConversation
from progpt_backend.constant import CUSTOM_PLAN, PREMIUM_PLAN
from projects.utils.s3_data_loader import extract_and_load_from_s3
from projects.utils.file_validation import FileValidator, create_error_data_instance, send_crawl_status_to_channel_layer
from super_admin.models import SuperAgentMap, SuperAgentCustomization

s3_instance = S3()

MESSAGES = get_response_messages()


class ProjectSettingChatbotUI(APIView):
    # permission_classes = [IsAuthenticated, IsMainPlatformUser]
    # authentication_classes = [MainPlatformJWTAuthentication]

    def is_subdomain_of_site(self, origin_url, base_domain):
        """Check if origin_url is a subdomain of base_domain."""
        extracted_origin = tldextract.extract(origin_url)
        extracted_base = tldextract.extract(base_domain)
        return extracted_origin.domain == extracted_base.domain and extracted_origin.suffix == extracted_base.suffix and extracted_origin.subdomain != '' and extracted_origin.domain + '.' + extracted_origin.suffix == extracted_base.domain + '.' + extracted_base.suffix  # it's a subdomain

    @get_project_setting_chatbot_ui_schema
    def get(self, request, id):
        try:
            app_or_web = request.query_params.get('device', '')
            origin = request.headers.get("origin", "").strip().rstrip('/')
            project_name_instance = Project.objects.get(id=id)
            project_setting_instance = ProjectSetting.objects.get(project=project_name_instance)

            # Check if this is a super agent and get custom settings
            custom_settings = None
            if project_name_instance.is_sa_agent:
                if not project_name_instance.is_active:
                    return Response(
                        {'message': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                if request.user.is_authenticated:
                    try:
                        super_agent_map = SuperAgentMap.objects.get(agent=project_name_instance, assigned_orgs=request.user.profile.last_selected_organization)
                        custom_settings = super_agent_map.custom_settings
                    except SuperAgentMap.DoesNotExist:
                        return Response(
                            {'message': 'You do not added the agent or don\'t have permission to access it'},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                else:
                    # For non-authenticated users, use org_id from params
                    org_id = request.query_params.get('org_id')
                    if not org_id:
                        return Response(
                            {'message': 'Organization id not provided'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    try:
                        super_agent_map = SuperAgentMap.objects.get(agent=project_name_instance, assigned_orgs_id=org_id)
                        custom_settings = super_agent_map.custom_settings
                    except SuperAgentMap.DoesNotExist:
                        return Response(
                            {'message': 'You do not added the agent or don\'t have permission to access it'},
                            status=status.HTTP_403_FORBIDDEN,
                        )

            # Use custom settings if available, otherwise use project settings
            settings_source = custom_settings if custom_settings else project_setting_instance

            is_share_allowed = settings_source.is_sharing_enabled
            is_user_authorized = False
            is_embedded_shared = settings_source.is_embedded_enabled
            is_mobile_bot_enabled = settings_source.mobile_bot_enabled
            conversation_id = request.query_params.get('conversationId', '')
            conversation_instance = None
            is_conversation_shared = False
            try:
                if conversation_id:
                    conversation_instance = ChatConversation.objects.get(id=conversation_id)
            except ChatConversation.DoesNotExist as e:
                print(e)

            if conversation_instance:
                is_conversation_shared = conversation_instance.is_share_enabled

            if request.user.is_authenticated:

                project_name_instance = Project.objects.get(id=id)
                is_user_authorized = ProjectMember.objects.filter(
                    project=project_name_instance,
                    user=request.user.profile,
                    role__in=[
                        ProjectMember.ORG_OWNER,
                        ProjectMember.ORG_ADMIN,
                        ProjectMember.PROJECT_ADMIN,
                    ],
                    invitation_accepted=True,
                ).exists()

            if not is_user_authorized and not is_share_allowed and not is_embedded_shared and not is_conversation_shared and not is_mobile_bot_enabled:
                # Project User can only chat, no access to settings
                return Response(
                    {'message': 'Invalid Request'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            path = settings_source.logo_image_url
            background_path = settings_source.background_image_url
            text_colour = settings_source.text_colour
            persona_title = settings_source.persona_title
            launcher_icon = settings_source.launcher_icon
            header_color = settings_source.header_color
            header_text_color = settings_source.header_text_color
            # Determine bucket path based on agent type
            if project_name_instance.is_sa_agent:
                if request.user.is_authenticated:
                    org_id = str(request.user.profile.last_selected_organization.id)
                else:
                    org_id = request.query_params.get('org_id', '')
                bucket_path = f"{org_id}/projects" if org_id else 'projects'
            else:
                bucket_path = 'projects'

            if path is not None:
                avatar_image_url = s3_instance.presigned_url(f'{path}', bucket_path, '', '')
            else:
                avatar_image_url = ''
            if background_path is not None:
                background_image_url = s3_instance.presigned_url(f'{background_path}', bucket_path, '', '')
            else:
                background_image_url = ''
            if launcher_icon is not None:
                launcher_icon_url = s3_instance.presigned_url(f'{launcher_icon}', bucket_path, 'attachment', '')
            else:
                launcher_icon_url = ''
            embeded_websites = settings_source.embedded_website or []
            matched_site = None
            for site in embeded_websites:
                is_sub_domain_enabled = False
                if isinstance(site, dict) and "url" in site:
                    site_url = site.get("url", "").strip().rstrip('/')
                    is_sub_domain_enabled = site.get('is_sub_domain_enabled', False)
                elif isinstance(site, str):
                    site_url = site.strip().rstrip('/')
                    site = {"url": site_url}
                if origin == site_url:
                    matched_site = site
                    break
                if is_sub_domain_enabled and self.is_subdomain_of_site(origin, site_url):
                    matched_site = site
                    break
            if matched_site:
                bot_dimensions = {
                    "width": matched_site.get("width", 500),
                    "height": matched_site.get("height", 500),
                    "position_x": matched_site.get("web_position_x", 20),
                    "position_y": matched_site.get("web_position_y", 20),
                    "width_type": matched_site.get("width_type", "px"),
                    "height_type": matched_site.get("height_type", "px"),
                }
            else:
                bot_dimensions = {"width": 500, "height": 500, "position_x": 20, "position_y": 20, "width_type": "px", "height_type": "px"}

            if app_or_web.lower() == "app":
                bot_dimensions = settings_source.mobile_bot_dimension
                matched_app_site = next((site for site in settings_source.embedded_website if site.get("app_name", "").strip().rstrip('/') == origin), None)
                if matched_app_site:
                    bot_dimensions = {
                        "width": matched_site.get("width", 500),
                        "height": matched_site.get("height", 500),
                        "position_x": matched_site.get("web_position_x", 20),
                        "position_y": matched_site.get("web_position_y", 20),
                        "width_type": matched_site.get("width_type", "px"),
                        "height_type": matched_site.get("height_type", "px"),
                    }
                else:
                    bot_dimensions = {"width": 500, "height": 500, "position_x": 20, "position_y": 20, "width_type": "px", "height_type": "px"}

            data_output = {
                'logo': avatar_image_url,
                'color': settings_source.theme_color,
                'background_img': background_image_url,
                'prompt': getattr(settings_source, 'custom_prompt', 'Send a message') if hasattr(settings_source, 'custom_prompt') else 'Send a message',
                'MEDIA_URL': settings.MEDIA_URL,
                'File_size_msg': MESSAGES['setting.chatbot-ui-file-msg'],
                'file_select': MESSAGES['setting.chatbot-ui-file-select'],
                'file_not_select': MESSAGES['setting.chatbot-ui-file-not-select'],
                'text_colour': text_colour,
                'persona_title': persona_title,
                'launcher_icon': launcher_icon_url,
                'header_color': header_color,
                'header_text_color': header_text_color,
                'emmbedded_enable': is_mobile_bot_enabled if app_or_web.lower() == "app" else is_embedded_shared,
                'dimensions': bot_dimensions,
                'type': getattr(settings_source, 'custom_persona_type', 'custom') if hasattr(settings_source, 'custom_persona_type') else 'custom',
            }
            return Response(data_output, status=status.HTTP_200_OK)
        except ProjectSetting.DoesNotExist:
            return Response(
                {'message': MESSAGES['error.agent_not_exist']},
                status=status.HTTP_404_NOT_FOUND,
            )

    @patch_project_setting_chatbot_ui_schema
    def patch(self, request, id):
        try:
            data = request.data
            request_user = User.objects.get(email=request.user.email)
            project_instance = Project.objects.get(id=id)

            # Check if this is a super agent and get custom settings
            settings_instance = None
            if project_instance.is_sa_agent:
                if not project_instance.is_active:
                    return Response(
                        {'message': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                if request.user.is_authenticated:
                    try:
                        super_agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)
                        settings_instance = super_agent_map.custom_settings
                    except SuperAgentMap.DoesNotExist:
                        return Response(
                            {'message': 'You do not added the agent or don\'t have permission to access it'},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                is_user_authorized = ProjectMember.objects.filter(
                    project=project_instance,
                    user=request.user.profile,
                    role__in=[
                        ProjectMember.ORG_OWNER,
                        ProjectMember.ORG_ADMIN,
                        ProjectMember.PROJECT_ADMIN,
                    ],
                    invitation_accepted=True,
                ).exists()

                if not is_user_authorized:
                    return Response(
                        {'message': MESSAGES['error.agent.access_denied']},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                serializer = SuperAgentCustomizationSerializer(settings_instance, data=data, partial=True)

            else:
                # Regular project authorization check
                is_user_authorized = ProjectMember.objects.filter(
                    project=project_instance,
                    user=request.user.profile,
                    role__in=[
                        ProjectMember.ORG_OWNER,
                        ProjectMember.ORG_ADMIN,
                        ProjectMember.PROJECT_ADMIN,
                    ],
                    invitation_accepted=True,
                ).exists()

                if not is_user_authorized:
                    return Response(
                        {'message': MESSAGES['error.agent.access_denied']},
                        status=status.HTTP_403_FORBIDDEN,
                    )

                settings_instance = ProjectSetting.objects.get(project=project_instance)

                serializer = ProjectSettingSerializer(settings_instance, data=data, partial=True)

            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            project_name = Project.objects.get(id=id)
            project_name.updated_at = datetime.now()
            project_name.save()

            # Track changes for logging
            changes = []

            # Handle custom prompt
            if 'custom_prompt' in data:
                current_prompt = getattr(settings_instance, 'custom_prompt', None) if hasattr(settings_instance, 'custom_prompt') else None
                if current_prompt is None:
                    changes.append(('Custom Greeting Prompt', 'Added'))
                elif current_prompt != data['custom_prompt']:
                    changes.append(('Custom Greeting Prompt', 'Updated'))
                settings_instance.custom_prompt = data['custom_prompt']

            # Handle persona title
            if 'persona_title' in data and hasattr(settings_instance, 'persona_title'):
                current_title = getattr(settings_instance, 'persona_title', None)
                if current_title is None:
                    changes.append(('Persona Title', 'Added'))
                elif current_title != data['persona_title']:
                    changes.append(('Persona Title', 'Updated'))
                settings_instance.persona_title = data['persona_title']

            # Handle launcher icon
            launcher_icon = serializer.validated_data.get('launcher_image')
            if launcher_icon and hasattr(settings_instance, 'launcher_icon'):
                current_launcher = getattr(settings_instance, 'launcher_icon', None)
                if current_launcher:
                    s3_instance.delete(current_launcher, 'projects')
                    changes.append(('Launcher Icon', 'Updated'))
                else:
                    changes.append(('Launcher Icon', 'Added'))
                if project_instance.is_sa_agent:
                    org_id = str(request.user.profile.last_selected_organization.id)
                    s3_path = f'{org_id}/projects'
                    file_path = f'launcherImage_{launcher_icon.name}'
                else:
                    project_id = str(project_instance.id)
                    s3_path = f'projects/{project_id}'
                    file_path = f'{project_id}/launcherImage_{launcher_icon.name}'
                s3_instance.post(f'launcherImage_{launcher_icon.name}', launcher_icon, s3_path, True)
                settings_instance.launcher_icon = file_path

            # Handle logo image
            uploaded_file = serializer.validated_data.get('logo_image')
            if uploaded_file and uploaded_file != 'null' and hasattr(settings_instance, 'logo_image_url'):
                current_logo = getattr(settings_instance, 'logo_image_url', None)
                if current_logo:
                    s3_instance.delete(current_logo, 'projects')
                    changes.append(('Logo Image', 'Updated'))
                else:
                    changes.append(('Logo Image', 'Added'))
                if project_instance.is_sa_agent:
                    org_id = str(request.user.profile.last_selected_organization.id)
                    s3_path = f'{org_id}/projects'
                    file_path = f'logoImage_{uploaded_file.name}'
                else:
                    project_id = str(project_instance.id)
                    s3_path = f'projects/{project_id}'
                    file_path = f'{project_id}/logoImage_{uploaded_file.name}'
                s3_instance.post(f'logoImage_{uploaded_file.name}', uploaded_file, s3_path, True)
                settings_instance.logo_image_url = file_path

            # Handle background image
            background_file = serializer.validated_data.get('background_image')
            if background_file and background_file != 'null' and hasattr(settings_instance, 'background_image_url'):
                current_bg = getattr(settings_instance, 'background_image_url', None)
                if current_bg:
                    s3_instance.delete(current_bg, 'projects')
                    changes.append(('Background Image', 'Updated'))
                else:
                    changes.append(('Background Image', 'Added'))
                if project_instance.is_sa_agent:
                    org_id = str(request.user.profile.last_selected_organization.id)
                    s3_path = f'{org_id}/projects'
                    file_path = f'bgImage_{background_file.name}'
                else:
                    project_id = str(project_instance.id)
                    s3_path = f'projects/{project_id}'
                    file_path = f'{project_id}/bgImage_{background_file.name}'
                s3_instance.post(f'bgImage_{background_file.name}', background_file, s3_path, False)
                settings_instance.background_image_url = file_path

            if 'header_color' in data and hasattr(settings_instance, 'header_color'):
                settings_instance.header_color = data['header_color']

            if 'header_text_color' in data and hasattr(settings_instance, 'header_text_color'):
                settings_instance.header_text_color = data['header_text_color']

            settings_instance.save()

            # Log all changes
            if changes:
                for item, action in changes:
                    if action == 'Updated':
                        event_type = EventLog.UPDATED
                    elif action == 'Added':
                        event_type = EventLog.ADDED
                    else:
                        continue

                    log_event(
                        project=project_instance,
                        event_type=event_type,
                        message=f'{item} has been {action}',
                        user=request_user,
                    )

            request.session['Upload_success'] = MESSAGES['success.updated-msg']
            upload_success = request.session.pop('Upload_success', None)

            return Response({'message': upload_success}, status=status.HTTP_200_OK)

        except Exception as e:
            print(e)
            return Response(
                {'message': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @delete_background_or_logo_project_setting_chatbot_ui_schema
    def delete(self, request, id=None):
        # Logic to handle deletion
        project_id = id
        if 'logo' in request.path:
            return self.delete_logo(request, project_id)
        elif 'background' in request.path:
            return self.delete_background(request, project_id)
        elif 'launcher-icon' in request.path:
            return self.delete_launcher_icon(request, project_id)

    def delete_logo(self, request, project_id):
        try:
            project_instance = Project.objects.get(id=project_id)

            # Handle super agents
            if project_instance.is_sa_agent:
                if not project_instance.is_active:
                    return Response(
                        {'message': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                try:
                    super_agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)
                    settings_instance = super_agent_map.custom_settings
                    if settings_instance.logo_image_url:
                        s3_instance.delete(settings_instance.logo_image_url, '')
                    settings_instance.logo_image_url = None
                    settings_instance.save()
                    return Response(
                        {'message': MESSAGES['chatbot.logo_deleted_successfully']},
                        status=status.HTTP_200_OK,
                    )
                except SuperAgentMap.DoesNotExist:
                    return Response(
                        {'message': 'You do not have permission to access this agent'},
                        status=status.HTTP_403_FORBIDDEN,
                    )

            # Regular project handling
            is_user_authorized = ProjectMember.objects.filter(
                project_id=project_id,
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
                    {'message': MESSAGES['chatbot.cannot-access-this-data']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
            if project_setting_instance.logo_image_url:
                s3_instance.delete(project_setting_instance.logo_image_url, 'projects')
            project_setting_instance.logo_image_url = None
            project_setting_instance.save()

            log_event(
                project=project_instance,
                event_type=EventLog.DELETED,
                user=request.user,
                message='Logo image has been removed',
            )

            return Response(
                {'message': MESSAGES['chatbot.logo_deleted_successfully']},
                status=status.HTTP_200_OK,
            )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'message': MESSAGES['chatbot.agent_setting_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {'error': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def delete_launcher_icon(self, request, project_id):
        try:
            project_instance = Project.objects.get(id=project_id)

            # Handle super agents
            if project_instance.is_sa_agent:
                if not project_instance.is_active:
                    return Response(
                        {'message': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                try:
                    super_agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)
                    settings_instance = super_agent_map.custom_settings
                    if settings_instance.launcher_icon:
                        s3_instance.delete(settings_instance.launcher_icon, '')
                    settings_instance.launcher_icon = None
                    settings_instance.save()
                    return Response(
                        {'message': MESSAGES['chatbot.launcher_icon_deleted_successfully']},
                        status=status.HTTP_200_OK,
                    )
                except SuperAgentMap.DoesNotExist:
                    return Response(
                        {'message': 'You do not have permission to access this agent'},
                        status=status.HTTP_403_FORBIDDEN,
                    )

            # Regular project handling
            is_user_authorized = ProjectMember.objects.filter(
                project_id=project_id,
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
                    {'message': MESSAGES['chatbot.cannot-access-this-data']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
            if project_setting_instance.launcher_icon:
                s3_instance.delete(project_setting_instance.launcher_icon, 'projects')
            project_setting_instance.launcher_icon = None
            project_setting_instance.save()

            log_event(
                project=project_instance,
                event_type=EventLog.DELETED,
                user=request.user,
                message='Launcher icon has been removed',
            )

            return Response(
                {'message': MESSAGES['chatbot.launcher_icon_deleted_successfully']},
                status=status.HTTP_200_OK,
            )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'message': MESSAGES['chatbot.agent_setting_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {'error': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def delete_background(self, request, project_id):
        """Delete the background image for the project setting."""
        try:
            project_instance = Project.objects.get(id=project_id)

            # Handle super agents
            if project_instance.is_sa_agent:
                if not project_instance.is_active:
                    return Response(
                        {'message': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                try:
                    super_agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)
                    settings_instance = super_agent_map.custom_settings
                    if settings_instance.background_image_url:
                        s3_instance.delete(settings_instance.background_image_url, '')
                    settings_instance.background_image_url = None
                    settings_instance.save()
                    return Response(
                        {'message': MESSAGES['chatbot.background_deleted_successfully']},
                        status=status.HTTP_200_OK,
                    )
                except SuperAgentMap.DoesNotExist:
                    return Response(
                        {'message': 'You do not have permission to access this agent'},
                        status=status.HTTP_403_FORBIDDEN,
                    )

            # Regular project handling
            is_user_authorized = ProjectMember.objects.filter(
                project_id=project_id,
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
                    {'message': MESSAGES['chatbot.cannot-access-this-data']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
            if project_setting_instance.background_image_url:
                s3_instance.delete(project_setting_instance.background_image_url, 'projects')
            project_setting_instance.background_image_url = None
            project_setting_instance.save()

            log_event(
                project=project_instance,
                event_type=EventLog.DELETED,
                user=request.user,
                message='Background image has been removed',
            )

            return Response(
                {'message': MESSAGES['chatbot.background_deleted_successfully']},
                status=status.HTTP_200_OK,
            )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'message': MESSAGES['chatbot.agent_setting_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {'error': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )


class ProjectSettingChatbotConversationView(APIView):
    # permission_classes = [IsAuthenticated, IsMainPlatformUser]
    # authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_chatbot_conversation_schema
    def get(self, request, id):
        try:
            project_name_instance = Project.objects.get(id=id)
            project_name_instance.last_updated = datetime.now()

            # Handle super agents
            if project_name_instance.is_sa_agent:
                if not project_name_instance.is_active:
                    return Response(
                        {'message': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                if request.user.is_authenticated:
                    try:
                        super_agent_map = SuperAgentMap.objects.get(agent=project_name_instance, assigned_orgs=request.user.profile.last_selected_organization)
                        settings_inst = super_agent_map.custom_settings
                    except SuperAgentMap.DoesNotExist:
                        return Response(
                            {'message': 'You do not added the agent or don\'t have permission to access it'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                else:
                    org_id = request.query_params.get('org_id')

                    if not org_id:
                        return Response(
                            {'message': 'Organization id not provided'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    try:
                        super_agent_map = SuperAgentMap.objects.get(agent=project_name_instance, assigned_orgs_id=org_id)
                        settings_inst = super_agent_map.custom_settings
                    except SuperAgentMap.DoesNotExist:
                        return Response(
                            {'message': 'You do not added the agent or don\'t have permission to access it'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                # Default values for super agents
                data_output = {
                    'citation': False,
                    'subscription_plan': 'premium',
                    'bot_ending_msg': '',
                    'branding': False,
                    'citation_view': 'always-hide',
                    'memorizing': False,
                    'is_collecting_leads': getattr(settings_inst, 'is_collecting_leads', False) if settings_inst else False,
                    'gpt_response': False,
                    'bool_memory': True,
                    'bool_response': True,
                    'bool_branding': True,
                    'sound_enabled': getattr(settings_inst, 'is_sound_enabled', False) if settings_inst else False,
                    'is_voice_input_enabled': getattr(settings_inst, 'is_voice_input_enabled', False) if settings_inst else False,
                    'is_image_video_response_enabled': getattr(settings_inst, 'is_image_video_response_enabled', False) if settings_inst else False,
                    'custom_greeting_message': getattr(settings_inst, 'custom_greeting_message', 'Hey! How can I assist you today?') if settings_inst else 'Hey! How can I assist you today?',
                    'project_id': id,
                    'is_custom_greeting_message_enabled': True,
                }
                return Response(data_output, status=status.HTTP_200_OK)

            # Regular project handling
            project_setting_inst = ProjectSetting.objects.get(project=project_name_instance)
            if request.user.is_authenticated:
                is_user_authorized = ProjectMember.objects.filter(
                    project=project_name_instance,
                    user=request.user.profile,
                    role__in=[
                        ProjectMember.ORG_OWNER,
                        ProjectMember.ORG_ADMIN,
                        ProjectMember.PROJECT_ADMIN,
                        ProjectMember.PROJECT_USER,
                    ],
                    invitation_accepted=True,
                ).exists()

                if not is_user_authorized:
                    return Response(
                        {'error': MESSAGES['error.agent.access_denied']},
                        status=status.HTTP_403_FORBIDDEN,
                    )

            bot_ending_msg = project_setting_inst.chatbot_ending_msg
            user_id = project_name_instance.user.id
            org_instance = project_name_instance.organization
            bill_instance = Profile.objects.get(id=project_name_instance.organization.owner)
            plan = bill_instance.subscription
            # plan_instance = PlansAndFeature.objects.get(name=plan.plan_name.name)

            if plan.plan_name.name not in [PREMIUM_PLAN, CUSTOM_PLAN]:
                project_setting_inst.is_voice_input_enabled = False
                project_setting_inst.is_image_video_response_enabled = False
            if plan.plan_name.name == 'free':
                project_setting_inst.is_memorization_enabled = False
                project_setting_inst.is_gpt_response_enabled = False
                project_setting_inst.is_progpt_branding_enabled = False
            elif plan.plan_name.name == 'standard':
                project_setting_inst.is_gpt_response_enabled = False
                project_setting_inst.is_progpt_branding_enabled = False
            else:
                pass
            project_setting_inst.save()
            data_output = {
                'citation': project_setting_inst.is_citation_show_enabled,
                'subscription_plan': plan.plan_name.name if plan else None,
                'bot_ending_msg': bot_ending_msg,
                'branding': project_setting_inst.is_progpt_branding_enabled,
                'citation_view': project_setting_inst.citation_view_type,
                'memorizing': project_setting_inst.is_memorization_enabled,
                'is_collecting_leads': project_setting_inst.is_collecting_leads,
                'gpt_response': project_setting_inst.is_gpt_response_enabled,
                'bool_memory': plan.can_memorize,
                'bool_response': plan.can_get_response_from_gpt,
                'bool_branding': plan.can_access_branding,
                'sound_enabled': project_setting_inst.is_sound_enabled,
                'is_voice_input_enabled': project_setting_inst.is_voice_input_enabled,
                'is_image_video_response_enabled': project_setting_inst.is_image_video_response_enabled,
                'custom_greeting_message': project_setting_inst.custom_greeting_message,
                'project_id': id,
                'is_custom_greeting_message_enabled': project_setting_inst.is_custom_greeting_message_enabled,
            }

            return Response(data_output, status=status.HTTP_200_OK)
        except Exception as e:
            traceback.print_exc()
            return Response(
                {'error': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @patch_project_setting_chatbot_conversation_schema
    def patch(self, request, id):
        project_id = id
        try:
            project_instance = Project.objects.get(id=project_id)

            # Handle super agents
            if project_instance.is_sa_agent:
                if not project_instance.is_active:
                    return Response(
                        {'message': MESSAGES['error.agent_not_found']},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                if request.user.is_authenticated:
                    try:
                        super_agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)
                        if super_agent_map.custom_settings:
                            settings_inst = super_agent_map.custom_settings
                            data = request.data

                            # Update available fields in SuperAgentCustomization
                            if 'is_collecting_leads' in data:
                                settings_inst.is_collecting_leads = bool(data['is_collecting_leads'])
                            if 'is_sound_enabled' in data:
                                settings_inst.is_sound_enabled = bool(data['is_sound_enabled'])
                            if 'is_voice_input_enabled' in data:
                                settings_inst.is_voice_input_enabled = bool(data['is_voice_input_enabled'])
                            if 'is_image_video_response_enabled' in data:
                                settings_inst.is_image_video_response_enabled = bool(data['is_image_video_response_enabled'])
                            if 'custom_greeting_message' in data:
                                settings_inst.custom_greeting_message = data['custom_greeting_message']
                            if 'chatbot_ending_msg' in data:
                                settings_inst.chatbot_ending_msg = data['chatbot_ending_msg']

                            settings_inst.save()
                            return Response(
                                {'message': MESSAGES['agent.values_updated_successfully']},
                                status=status.HTTP_200_OK,
                            )
                    except SuperAgentMap.DoesNotExist:
                        return Response(
                            {'error': 'You do not have permission to access this agent'},
                            status=status.HTTP_403_FORBIDDEN,
                        )

                return Response(
                    {'error': 'Super agent configuration not found'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Regular project handling
            bill_instance = Profile.objects.get(id=project_instance.organization.owner)
            plan = bill_instance.subscription
        except Project.DoesNotExist:
            return Response(
                {'message': MESSAGES['agent.agent_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )

        project_member = ProjectMember.objects.get(project=project_instance, user=request.user.profile, invitation_accepted=True)
        if request.user.id != project_instance.user_id and project_member.role == project_member.PROJECT_USER:
            return Response(
                {'message': MESSAGES['chatbot.cannot-access-this-data']},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        data = request.data

        feature_checks = {
            "is_citation_show_enabled": ("can_access_citation", "Your plan does not have access to citation features."),
            "is_progpt_branding_enabled": ("can_access_branding", "Your plan does not have access to branding features."),
            "is_collecting_leads": ("can_access_lead_generation", "Your plan does not have access to lead features."),
            "is_sound_enabled": ("can_access_sound_notification", "Your plan does not have access to sound notification features."),
            "is_memorization_enabled": ("can_memorize", "Your plan does not have access to memorization features."),
            "is_voice_input_enabled": ("can_access_voice_input", "Your plan does not have access to voice input features."),
        }

        for feature, (plan_attr, error_msg) in feature_checks.items():
            if feature in data and not getattr(plan, plan_attr, False):
                return Response({'error': error_msg}, status=status.HTTP_403_FORBIDDEN)

        serializer = ProjectSettingChatbotConversationSerializer(data=data, partial=True, user_plan=plan.plan_name.name)

        if not serializer.is_valid():
            print(serializer.errors)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        project_setting_instance = ProjectSetting.objects.get(project_id=project_id)

        validated_data = serializer.validated_data
        for key, value in validated_data.items():
            setattr(project_setting_instance, key, value)
        project_setting_instance.save()

        return Response(
            {'message': MESSAGES['agent.values_updated_successfully']},
            status=status.HTTP_200_OK,
        )


class ProjectSettingChatbotCustompersona(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_chatbot_custompersona
    def get(self, request, id):
        try:
            project_inst = Project.objects.get(id=id)
            user_experience_inst = ProjectSetting.objects.get(project=project_inst)
            custom_persona = user_experience_inst.custom_persona

            return Response(
                {'project_id': id, 'custom_prompt': custom_persona},
                status=status.HTTP_200_OK,
            )
        except Project.DoesNotExist:
            return Response(
                {'error': MESSAGES['error.agent_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'error': MESSAGES['error.agent.setting_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {'message': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @patch_project_setting_chatbot_custompersona
    def patch(self, request, id):
        serializer = ProjectSettingChatbotCustompersonaSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        request_user = User.objects.get(email=request.user.email)
        try:
            project_id = id
            custom_prompt = serializer.validated_data.get('custom_prompt')
            project_inst = Project.objects.get(id=project_id)
            user_experience_inst = ProjectSetting.objects.get(project=project_inst)

            user_experience_inst.custom_persona = custom_prompt
            user_experience_inst.save()

            project_inst.updated_at = datetime.now()
            project_inst.save()
            log_event(
                project=project_inst,
                event_type=EventLog.UPDATED,
                user=request_user,
                message=f'Custom persona updated for agent {project_inst.name}.',
            )

            return Response(
                {
                    'project_id': project_id,
                    'message': 'Custom persona updated successfully.',
                    'custom_prompt': custom_prompt,
                },
                status=status.HTTP_200_OK,
            )
        except Project.DoesNotExist:
            return Response(
                {'error': MESSAGES['error.agent_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'error': MESSAGES['error.agent.setting_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {'message': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# # @method_decorator(name='dispatch')
class ProjectSettingManageFiles(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_manage_files_schema
    def get(self, request, id):
        project_id = id
        if not project_id:
            return Response(
                {'message': MESSAGES['chatbot.id-not-found-in-params']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        project_instance = Project.objects.get(id=project_id)
        files = DataSource.objects.filter(project=project_instance, type=DataSource.Uploads)
        data_arr = []
        if len(files) > 0:
            for pdf in files:
                data_obj = {}
                file_name = pdf.name
                file_id = pdf.id
                data_obj['name'] = file_name
                data_obj['id'] = file_id
                data_obj['crawled_status'] = pdf.crawled_status
                last_updated_value = str(pdf.updated_at)
                data_obj['updated_at'] = last_updated_value
                data_arr.append(data_obj)

        # Fetching response messages
        # messages_file_path = os.path.join(settings.STATICFILES_DIRS[0], 'json/translation/en.json')
        # deleting_item_msg, pages_delete_success = '', ''
        # if os.path.exists(messages_file_path):
        #     with open(messages_file_path, 'r') as json_file:
        #         data = json.load(json_file)
        #         deleting_item_msg = ('Deleting_item_msg', '')
        #         pages_delete_success = data.get('Success', {}).get('pages_delete_success', '')

        if len(data_arr) > 0:
            data_arr.sort(key=lambda x: x['updated_at'], reverse=True)
            data_output = {'data': data_arr, 'project_id': project_id}
        else:
            data_output = {'data': [], 'project_id': project_id}
        return Response(data_output, status=status.HTTP_200_OK)

    @delete_project_setting_manage_files_schema
    def delete(self, request, id):
        file_id = id
        request_user = User.objects.get(email=request.user.email)
        if not file_id:
            return Response(
                {'message': MESSAGES['chatbot.id-not-found-in-params']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            file_instance = DataSource.objects.get(id=file_id, type=DataSource.Uploads)
        except Exception as e:
            return Response(
                {'message': MESSAGES['chatbot.file_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        file_instance = DataSource.objects.get(id=file_id)
        project_instance = Project.objects.get(id=file_instance.project.id)
        project_member = ProjectMember.objects.get(project=project_instance, user=request.user.profile)
        if request.user.id != project_instance.user_id and project_member.role == project_member.PROJECT_USER:
            return Response(
                {'message': MESSAGES['chatbot.cannot-access-this-data']},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        file_path = os.path.join(settings.MEDIA_ROOT, f'{str(file_instance.data_url)}')
        delete_embeddings(file_instance)
        s3_instance.delete(file_instance.data_url, 'projects')
        if os.path.exists(file_path):
            os.remove(file_path)
        log_event(
            project=project_instance,
            event_type=EventLog.DELETED,
            user=request_user,
            message=f'{file_instance.name} has been deleted',
        )
        file_instance.delete()
        data_output = {
            'messge': MESSAGES['chatbot.file_deleted_successfully'],
            'status_code': status.HTTP_200_OK,
        }
        return Response(data_output, status=status.HTTP_200_OK)


class ProjectSettingConfluence(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_confluence
    def get(self, request, project_id):
        project_instance = Project.objects.get(id=project_id)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)
        if datetime.now(timezone.utc) > bill_instance.plan_expiry_at:
            bill_instance.is_plan_expired = True
            bill_instance.save()

        output_data = {
            'is_plan_expired': bill_instance.is_plan_expired,
            'can_add_sub_url': bill_instance.subscription.can_show_attachments,
        }

        return Response(output_data, status=status.HTTP_200_OK)

    @post_project_setting_confluence
    def post(self, request, project_id):
        confluence_serializer = ConfluenceProjectSerializer(data=request.data)
        request_user = User.objects.get(email=request.user.email)
        if not confluence_serializer.is_valid():
            return Response(confluence_serializer.errors, status.HTTP_400_BAD_REQUEST)
        email = request.user.email
        user_instance = User.objects.get(email=email)
        project_instance = Project.objects.get(id=project_id)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)

        if not bill_instance.subscription.can_access_confluence:
            return Response({'error': 'Your plan does not have access to confluence features.'}, status=status.HTTP_403_FORBIDDEN)

        if bill_instance.plan_expiry_at < datetime.now(timezone.utc):
            bill_instance.is_expired = True
            bill_instance.save()
        plan = bill_instance.subscription
        plan_instance = PlansAndFeature.objects.get(name=plan.plan_name.name)
        bool_attach = plan_instance.can_show_attachments
        # ------------- Fetching message -------------------------------------------
        loader_msg = MESSAGES['loader-message']
        blank_field_msg = MESSAGES['setting.confluence-field-msg']
        invalid_email = MESSAGES['setting.confluence-invalid-email']
        if not confluence_serializer.is_valid():
            return Response(confluence_serializer.errors, status.HTTP_400_BAD_REQUEST)
        if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and plan == 'free':
            request.session['Upload_success'] = MESSAGES['plan-expired']
            upload_success = request.session.pop('Upload_success', None)
            return Response(
                {'success': False, 'error': upload_success},
                status=status.HTTP_400_BAD_REQUEST,
            )

        elif bill_instance.is_plan_expired:
            request.session['Upload_success'] = MESSAGES['plan-expired']
            upload_success = request.session.pop('Upload_success', None)
            return Response(
                {'success': False, 'error': upload_success},
                status=status.HTTP_400_BAD_REQUEST,
            )
        elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
            return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

        project_id = confluence_serializer.validated_data.get('id')
        project_name_instance = Project.objects.get(id=project_id)
        username = confluence_serializer.validated_data.get('username', '')
        if username:
            space_keys_json = confluence_serializer.validated_data.get('space_keys_json', [])
            api_key = confluence_serializer.validated_data.get('api_key')
            confluence_url = confluence_serializer.validated_data.get('confluence_url')
            encoded_api_key = base64.b64encode(api_key.encode()).decode('utf-8')
            existingConfluence = DataSource.objects.filter(
                data_url=confluence_url,
                confluence_username=username,
                project_id=project_id,
            )
            existing_space_keys = []
            existing_space_keys = [item.name for item in existingConfluence]
            new_space_keys = [item for item in space_keys_json if item.get('space_key') not in existing_space_keys]
            if new_space_keys:
                for item in space_keys_json:
                    confluence_instance = DataSource(
                        project=project_name_instance,
                        data_url=confluence_url,
                        name=item.get('space_key', []),
                        crawled_status='pending',
                        type=DataSource.Confluence,
                        confluence_username=username,
                        confluence_api_key=encoded_api_key,
                        is_fetch_attachments_enabled=item.get('key', False),
                        updated_at=datetime.now(),
                        created_at=datetime.now(),
                        user=request_user,
                        auto_crawl_time=item.get("url_crawl", "never"),
                    )
                    confluence_instance.save()
                    log_event(project=project_instance, event_type=EventLog.ADDED, user=request_user, message=f'Confulence {confluence_url} has been added', data_source=confluence_instance)
                    config = {
                        'confluence_url': confluence_url,
                        'username': username,
                        'api_key': api_key,
                        'space_key': [[item.get('space_key'), item.get('key')]],
                    }
                    data_chunk = confluence_dataChunk_creation(data_src=confluence_instance, configuration=config)
                    trigger_lambda(event_type=LambdaEvent.Q2, data_source_id=confluence_instance.pk, chunk_id=data_chunk.pk)
                    # generate_url_confluence_embeddings.delay(
                    #     input=config,
                    #     project_id=project_id,
                    #     profile_id=bill_instance.pk,
                    #     data_source_id=confluence_instance.pk,
                    #     user=request.user.email,
                    # )

            else:
                request.session['Upload_success'] = MESSAGES['setting.confluence-space-key']
                upload_success = request.session.pop('Upload_success', None)
                return Response(
                    {'success': False, 'error': upload_success},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            request.session['Upload_success'] = MESSAGES['success.conflunce-added-success-msg']
            upload_success = request.session.pop('Upload_success', None)
            return Response(
                {'success': True, 'message': upload_success},
                status=status.HTTP_200_OK,
            )
        return Response(
            {
                'bool_attach': bool_attach,
                'loader_msg': loader_msg,
                'blank_field_msg': blank_field_msg,
                'invalid_email': invalid_email,
            },
            status=status.HTTP_200_OK,
        )


class ProjectSettingManageConfluenceView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_manage_confluence_view_schema
    def get(self, request, id):
        project_instance = Project.objects.get(id=id)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)
        project_id = id
        if not project_id:
            return Response(
                {'message': MESSAGES['chatbot.id-not-found-in-params']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        project_instance = Project.objects.get(id=project_id)
        confluence_files = DataSource.objects.filter(project=project_instance, type=DataSource.Confluence)
        data_arr = []
        if len(confluence_files) > 0:
            for confluence in confluence_files:
                data_obj = {}
                data_obj['space_key'] = confluence.name
                data_obj['name'] = confluence.data_url
                data_obj['updated_at'] = confluence.updated_at
                data_obj['id'] = confluence.id
                data_obj['crawled_status'] = confluence.crawled_status
                data_obj['is_attachment_enabled'] = confluence.is_fetch_attachments_enabled
                data_arr.append(data_obj)

        # ------------- Fetching message --------------------------------------------

        if len(data_arr) > 0:
            data_arr.sort(key=lambda x: x['updated_at'], reverse=True)
            data_output = {
                'data': data_arr,
                'project_id': project_id,
                'can_attach': bill_instance.subscription.can_show_attachments,
            }
        else:
            data_output = {
                'data': [],
                'project_id': project_id,
                'can_attach': bill_instance.subscription.can_show_attachments,
            }

        return Response(data_output, status=status.HTTP_200_OK)

    @delete_project_setting_manage_confluence_view_schema
    def delete(self, request, id):
        file_id = id
        if not file_id:
            return Response(
                {'message': MESSAGES['chatbot.id-not-found-in-params']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            file_instance = DataSource.objects.get(id=file_id, type=DataSource.Confluence)
        except Exception as e:
            return Response(
                {'message': MESSAGES['chatbot.confluence_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        file_instance = DataSource.objects.get(id=file_id)
        project_instance = Project.objects.get(id=file_instance.project.id)
        project_member = ProjectMember.objects.get(project=project_instance, user=request.user.profile)
        if request.user.id != project_instance.user_id and project_member.role == project_member.PROJECT_USER:
            return Response(
                {'message': MESSAGES['chatbot.cannot-access-this-data']},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        delete_embeddings(file_instance)
        event_object = EventLog.objects.filter(data_source_id=file_instance.id)
        event_object.delete()
        request_user = User.objects.get(email=request.user.email)
        log_event(
            project=project_instance,
            event_type=EventLog.DELETED,
            user=request_user,
            message=f'Space key with {file_instance.name} of confluence {file_instance.data_url} has been deleted',
        )
        file_instance.delete()
        data_output = {
            'messge': MESSAGES['chatbot.confluence_deleted_successfully'],
            'status_code': status.HTTP_200_OK,
        }
        return Response(data_output, status=status.HTTP_200_OK)


class ProjectSettingUploadFiles(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def get(self, request, project_id):
        project_instance = Project.objects.get(id=project_id)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)
        if datetime.now(timezone.utc) > bill_instance.plan_expiry_at:
            bill_instance.is_plan_expired = True
            bill_instance.save()

        output_data = {
            'is_plan_expired': bill_instance.is_plan_expired,
            'can_attach': bill_instance.subscription.can_show_attachments,
        }

        return Response(output_data, status=status.HTTP_200_OK)

    @post_project_setting_upload_files_schema
    def post(self, request, project_id):
        # Getting data from serializer
        serializer = ProjectSettingUploadFilesSerializer(data=request.data)
        request_user = User.objects.get(email=request.user.email)

        # Checking if serializer is valid
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        project_id = serializer.validated_data.get('id')
        project_instance = Project.objects.get(id=project_id)
        org_instance = project_instance.organization
        bill_instance = Profile.objects.get(id=org_instance.owner)

        if not bill_instance.subscription.can_access_files:
            return Response({'error': 'Your plan does not have access to files features.'}, status=status.HTTP_403_FORBIDDEN)

        base_dir = os.path.join(settings.MEDIA_ROOT, str(project_id))
        if not os.path.exists(base_dir):
            os.makedirs(base_dir)

        file_upload_loader_msg = MESSAGES['setting.files-loader']

        hidden_files = serializer.validated_data.get('hidden_files')

        if hidden_files:
            plan = bill_instance.subscription

            plan_expired = (plan.plan_name.name == 'free' and datetime.now(timezone.utc) > bill_instance.plan_expiry_at) or bill_instance.is_plan_expired

            if plan_expired is True:
                request.session['Expired'] = MESSAGES['plan-expired']
                file_error = request.session.pop('Expired', None)
                context = {
                    'error': file_error,
                    'project': project_id,
                    'file_upload_loader_msg': file_upload_loader_msg,
                }
                return Response(context, status=status.HTTP_400_BAD_REQUEST)
            elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
                return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

            files = hidden_files
            file_option = serializer.validated_data.get('file_value')
            for file in files:
                if file.size > MAX_FILE_SIZE:
                    request.session['Error'] = MESSAGES['create-project.file-size-error']
                    file_error = request.session.pop('Error', None)
                    context = {
                        'error': file_error,
                        'project': project_id,
                        'file_upload_loader_msg': file_upload_loader_msg,
                    }
                    return Response(context, status=status.HTTP_403_FORBIDDEN)

                file_path = os.path.join(base_dir, file.name)
                try:

                    if any(file_path.lower().endswith(f'.{file_type}') for file_type in FILE_TYPES):
                        existing_file = DataSource.objects.filter(project=project_instance, type=DataSource.Uploads, name=file.name)
                        already_existing_files = list(existing_file)
                        if file_option == 'Keep Both':
                            file_name = generate_new_file_drive_name(file.name, project_instance.id)
                            file_path = os.path.join(base_dir, file_name)
                        elif file_option == 'Replace':
                            file_name = str(file.name)
                            folder_name = str(project_id)
                            s3_instance.delete(file.name, f'projects/{folder_name}')
                            for already_existing_file in already_existing_files:
                                file_path = os.path.join(base_dir, already_existing_file.name)
                                delete_embeddings(already_existing_file)
                                already_existing_file.delete()
                        else:
                            file_name = str(file.name)

                        with open(file_path, 'wb+') as destination:
                            for chunk in file.chunks():
                                destination.write(chunk)

                        # Validate file for corruption and password protection
                        validation_result = FileValidator.validate_file(file_path, file_name)

                        if validation_result['is_corrupt']:
                            error_message = "Unable to process the file"
                            data_instance = create_error_data_instance(file_name, project_instance, request_user, error_message, "files")
                            data_instance.save()
                            send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
                            log_event(
                                project=project_instance,
                                event_type=EventLog.ADDED,
                                user=request_user,
                                message=f"File {file.name} has been added",
                            )
                            continue

                        if validation_result['is_password_protected']:
                            error_message = "Unable to read protected file"
                            data_instance = create_error_data_instance(file_name, project_instance, request_user, error_message, "files")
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
                            name=file_name,
                            data_url=f'{project_instance.id}/{file.name}',
                            crawled_status='pending',
                            type=DataSource.Uploads,
                            updated_at=datetime.now(),
                            created_at=datetime.now(),
                            user=request_user,
                        )
                        data_instance.save()
                        log_event(project=project_instance, event_type=EventLog.ADDED, user=request_user, message=f'File {file_name} has been added', data_source=data_instance)
                        folder_name = str(project_instance.id)
                        # Uploading files to s3 and running an asynchronous crawl function
                        s3_instance.upload_file_to_s3(file, str(file_name), f'projects/{folder_name}')
                        # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                        trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)

                    else:
                        request.session['Error'] = MESSAGES['setting.files-format']
                        file_error = request.session.pop('Error', None)
                        context = {
                            'error': file_error,
                            'project': project_id,
                            'file_upload_loader_msg': file_upload_loader_msg,
                        }
                        return Response(context, status=status.HTTP_403_FORBIDDEN)

                except Exception as e:
                    print('project.views.project_setting_upload_files', e)
                    request.session['corrupt_file'] = MESSAGES['setting.file-corrupt']
                    corrupt_file = request.session.pop('corrupt_file', None)
                    context = {
                        'corrupt_file': corrupt_file,
                        'project': project_id,
                        'file_upload_loader_msg': file_upload_loader_msg,
                    }
                    return Response(context, status=status.HTTP_400_BAD_REQUEST)

        project_instance.updated_at = datetime.now()
        project_instance.save()

        request.session['Upload_success'] = MESSAGES['success.file-uploaded-success']
        upload_success = request.session.pop('Upload_success', None)

        context = {
            'Upload_success': upload_success,
            'project': project_id,
            'file_upload_loader_msg': file_upload_loader_msg,
        }

        return Response(context, status=status.HTTP_200_OK)


class ProjectSettingURLFilesView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def get(self, request, project_id):
        project_instance = Project.objects.get(id=project_id)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)
        if datetime.now(timezone.utc) > bill_instance.plan_expiry_at:
            bill_instance.is_plan_expired = True
            bill_instance.save()

        output_data = {
            'is_plan_expired': bill_instance.is_plan_expired,
            'can_add_sub_url': bill_instance.subscription.can_show_attachments,
        }

        return Response(output_data, status=status.HTTP_200_OK)

    @post_project_setting_url_files_view_schema
    def post(self, request, project_id):
        request_user = User.objects.get(email=request.user.email)
        data = request.data
        serializer = URLProjectSerializer(data=data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        project_id = serializer.validated_data.get('id')
        org_instance = Project.objects.get(id=project_id).organization
        bill_instance = Profile.objects.get(id=org_instance.owner)

        if not bill_instance.subscription.can_access_url:
            return Response({'error': 'Your plan does not have access to URL features.'}, status=status.HTTP_403_FORBIDDEN)

        if bill_instance.plan_expiry_at < datetime.now(timezone.utc):
            bill_instance.is_plan_expired = True
            bill_instance.save()

        plan = bill_instance.subscription

        if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and plan.plan_name.name == 'free':
            request.session['url_error'] = MESSAGES.get('plan-expired', '')
            upload_success = request.session.pop('url_error', None)
            return Response(
                {'success': False, 'error': upload_success},
                status=status.HTTP_403_FORBIDDEN,
            )

        elif bill_instance.is_plan_expired:
            request.session['url_error'] = MESSAGES.get('plan-expired', '')
            upload_success = request.session.pop('url_error', None)
            return Response(
                {'success': False, 'error': upload_success},
                status=status.HTTP_403_FORBIDDEN,
            )
        elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
            return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

        project_name_instance = Project.objects.get(id=project_id)
        data_urls_instance = DataSource.objects.filter(project=project_name_instance, type='webUrl')
        data_url_list = list(data_urls_instance.values_list(flat=True))

        url_json = serializer.validated_data.get('url_keys')
        url_keys = url_json
        file_value = serializer.validated_data.get('file_value')
        url_list = [item['url'] for item in url_keys if item['url']]
        already_exist = set()
        for i in url_list:
            already_exist.add(i)
        name_object_list = []
        for i in data_url_list:
            already_exist_instance = DataSource.objects.get(id=i)
            name_object_list.append(already_exist_instance)
        response_list = []
        for i in name_object_list:
            if i.name in already_exist:
                response_list.append({'file_name': i.name})
            else:
                pass
        if file_value is None and len(response_list) > 0:
            return Response({'message': response_list}, status=status.HTTP_409_CONFLICT)

        valid_url_list = []
        for url in url_list:
            if url:
                valid_url_list.append(url)

        if file_value == 'Replace' and valid_url_list:
            for i in name_object_list:
                if i.name in valid_url_list:
                    delete_embeddings(i)  # i is the data_src
                    data_object = DataSource.objects.get(id=i.id)
                    data_object.delete()
                else:
                    pass
        if valid_url_list:
            url_keys = url_keys
            for item in url_keys:
                url_instance = DataSource(
                    project=project_name_instance,
                    data_url=item.get('url', ''),
                    name=item.get('url', ''),
                    type=DataSource.WebURL,
                    crawled_status='pending',
                    is_fetch_attachments_enabled=item.get('key', False),
                    updated_at=datetime.now(),
                    created_at=datetime.now(),
                    user=request_user,
                    auto_crawl_time=item.get("url_crawl", "never"),
                )
                url_instance.save()
                log_event(project=project_name_instance, event_type=EventLog.ADDED, user=request_user, message=f"URL {item.get('url', '')} has been added", data_source=url_instance)
                urls = [item]
                # q1_process.delay(data_source_id=url_instance.pk, billing_instance_id=bill_instance.pk)
                trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=url_instance.pk, billing_instance_id=bill_instance.pk)
                # generate_url_confluence_embeddings.delay(
                #     input=urls,
                #     project_id=project_id,
                #     profile_id=bill_instance.pk,
                #     data_source_id=url_instance.pk,
                #     user=request.user.email,
                # )
            request.session['Upload_success'] = MESSAGES.get('success.url-added-succss-msg', '')
            upload_success = request.session.pop('Upload_success', None)

        return Response(
            {'success': True, 'message': upload_success},
            status=status.HTTP_200_OK,
        )


class ProjectSettingManageURLFilesView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_url_files_view_schema
    def get(self, request, id):
        project_instance = Project.objects.get(id=id)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)
        project_id = id
        if not project_id:
            return Response(
                {'message': MESSAGES['chatbot.id-not-found-in-query']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        project_instance = Project.objects.get(id=project_id)
        urls = DataSource.objects.filter(project=project_instance, type=DataSource.WebURL)
        data_arr = []
        if urls:
            for url_data in urls:
                data_obj = {}
                data_obj['url'] = url_data.data_url
                data_obj['updated_at'] = url_data.updated_at
                data_obj['crawled_status'] = url_data.crawled_status
                data_obj['id'] = url_data.id
                data_obj['is_attachment_enabled'] = url_data.is_fetch_attachments_enabled
                data_arr.append(data_obj)
        if len(data_arr) > 0:
            data_arr.sort(key=lambda x: x['updated_at'], reverse=True)
            data_output = {
                'project_id': project_id,
                'data': data_arr,
                'can_attach': bill_instance.subscription.can_show_attachments,
            }
        else:
            data_output = {
                'project_id': project_id,
                'data': [],
                'can_attach': bill_instance.subscription.can_show_attachments,
            }
        return Response(data_output, status=status.HTTP_200_OK)

    @delete_project_setting_url_files_view_schema
    def delete(self, request, id):
        file_id = id
        if not file_id:
            return Response(
                {'message': MESSAGES['chatbot.id-not-found-in-params']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            file_instance = DataSource.objects.get(id=file_id, type=DataSource.WebURL)
        except Exception as e:
            return Response(
                {'message': MESSAGES['chatbot.url_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        file_instance = DataSource.objects.get(id=file_id)
        project_instance = Project.objects.get(id=file_instance.project.id)
        project_member = ProjectMember.objects.get(project=project_instance, user=request.user.profile)
        if request.user.id != project_instance.user_id and project_member.role == project_member.PROJECT_USER:
            return Response(
                {'message': MESSAGES['chatbot.cannot-access-this-data']},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        delete_embeddings(file_instance)

        event_object = EventLog.objects.filter(data_source_id=file_instance.id)
        event_object.delete()
        request_user = User.objects.get(email=request.user.email)
        log_event(
            project=project_instance,
            event_type=EventLog.DELETED,
            user=request_user,
            message=f'{file_instance.data_url} has been deleted',
        )
        file_instance.delete()
        data_output = {
            'message': MESSAGES['chatbot.url_deleted_successfully'],
            'status_code': status.HTTP_200_OK,
        }
        return Response(data_output, status=status.HTTP_200_OK)


class ProjectSettingDatabaseView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_database_view_schema
    def get(self, request, id):
        project_id = id
        if not project_id:
            return Response(
                {'message': MESSAGES['chatbot.id-not-found-in-query']},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            project_instance = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response(
                {'message': MESSAGES['chatbot.project_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Fetch database entries linked to the project
        databases = DataSource.objects.filter(project=project_instance, type=DataSource.Database)
        data_arr = []

        if databases.exists():
            for db in databases:
                data_obj = {
                    'db_type': db.db_type,
                    'db_host': db.db_host,
                    'db_port': db.db_port,
                    'db_username': db.db_username,
                    'db': db.name,
                }
                data_arr.append(data_obj)

        if data_arr:
            data_output = {'project_id': project_id, 'database_details': data_arr}
        else:
            data_output = {'project_id': project_id, 'database_details': []}

        return Response(data_output, status=status.HTTP_200_OK)


class ProjectSettingShareLinkView(APIView):

    @get_project_setting_share_link_view
    def get(self, request, id, conversation_id=None):
        try:
            if conversation_id:
                conversation_instance = ChatConversation.objects.get(id=conversation_id)

        except ChatConversation.DoesNotExist as e:
            return Response({'message': MESSAGES['error.conversation_not_found']}, status=status.HTTP_404_NOT_FOUND)

        try:
            project_value = Project.objects.get(id=id)
        except Project.DoesNotExist:
            return Response(
                {'message': MESSAGES['error.agent_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )

        data = {}

        if project_value.is_sa_agent:
            if not project_value.is_active:
                return Response(
                    {'message': MESSAGES['error.agent_not_found']},
                    status=status.HTTP_404_NOT_FOUND,
                )
            # Handle super admin agent settings
            if not request.user.is_authenticated:
                org_id = request.query_params.get('org_id')
                if not org_id:
                    return Response({"message": "Organization id not provided", "status_code": status.HTTP_400_BAD_REQUEST})
            else:
                org_id = request.user.profile.last_selected_organization.id
            try:
                agent_map = SuperAgentMap.objects.get(agent=project_value, assigned_orgs=org_id)
                custom_settings = agent_map.custom_settings

                data["enable"] = custom_settings.is_sharing_enabled if custom_settings else False
                data["embedded_enable"] = custom_settings.is_embedded_enabled if custom_settings else False
                data["teams_integrated"] = False
                data["slack_integrated"] = False
                data["mobile_bot_enabled"] = False
                data["is_conversation_plateform_enabled"] = False

            except SuperAgentMap.DoesNotExist:
                return Response(
                    {'message': 'You do not added the agent or don\'t have permission to access it'},
                    status=status.HTTP_403_FORBIDDEN,
                )
        else:
            # Handle regular project settings
            try:
                project_setting_instance = ProjectSetting.objects.get(project=project_value)
                data["teams_integrated"] = project_setting_instance.is_team_integrated
                data["slack_integrated"] = project_setting_instance.is_slack_integrated
                data["mobile_bot_enabled"] = project_setting_instance.mobile_bot_enabled
                data["is_conversation_plateform_enabled"] = project_setting_instance.is_conversation_plateform_enabled
                data["enable"] = project_setting_instance.is_sharing_enabled
                data["embedded_enable"] = project_setting_instance.is_embedded_enabled
            except ProjectSetting.DoesNotExist:
                return Response(
                    {'message': MESSAGES['error.agent_not_found']},
                    status=status.HTTP_404_NOT_FOUND,
                )

        # Construct URL with current organization subdomain
        if request.user.is_authenticated:
            subdomain = request.user.profile.last_selected_organization.subdomain
        else:
            org_id = request.query_params.get('org_id')
            if org_id:
                org = Organization.objects.get(id=org_id)
                subdomain = org.subdomain
            else:
                return Response(
                    {'message': 'Organization id is required.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        base_url = settings.CONVERSATION_FRONTEND_URL
        data['url'] = base_url.replace('://', f'://{subdomain}.') if base_url else None

        if conversation_id:
            data["converstion_shared"] = conversation_instance.is_share_enabled

        # Add deployment restrictions based on project visibility
        data["is_public"] = project_value.is_public

        if data.get("enable"):
            try:
                api_key_obj = ApiKey.objects.filter(project=project_value, api_type=ApiKey.SHARE_CHAT, organization=request.user.profile.last_selected_organization if request.user.is_authenticated else org).first()
                if api_key_obj:
                    token = encrypt_data(str(api_key_obj.key))
                    data['ref'] = token

            except ApiKey.DoesNotExist as e:
                if not project_value.is_sa_agent:
                    project_setting_instance = ProjectSetting.objects.get(project=project_value)
                    project_setting_instance.is_sharing_enabled = False
                    project_setting_instance.save(update_fields=['is_sharing_enabled'])

        return Response(
            data,
            status=status.HTTP_200_OK,
        )

    @patch_project_setting_share_link_view
    def patch(self, request, id, conversation_id=None):
        try:
            project_instance = Project.objects.get(id=id, is_active=True)

            # Check authorization for super admin agents
            if project_instance.is_sa_agent:
                # Allow if agent is public or user's org has access
                is_user_authorized = SuperAgentMap.objects.filter(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization).exists()
            else:
                # Regular project authorization
                is_user_authorized = ProjectMember.objects.filter(
                    project=project_instance,
                    user=request.user.profile,
                    role__in=[
                        ProjectMember.ORG_OWNER,
                        ProjectMember.ORG_ADMIN,
                        ProjectMember.PROJECT_ADMIN,
                        ProjectMember.PROJECT_USER,
                    ],
                    invitation_accepted=True,
                ).exists()

            if not is_user_authorized:
                return Response(
                    {'message': MESSAGES['error.agent.access_denied']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            has_datasources = DataSource.objects.filter(project=project_instance).exists()
            has_mcp_enabled = ProjectMcpBinding.objects.filter(project=project_instance, is_enabled=True).exists()

            if not has_datasources and not has_mcp_enabled:
                return Response(
                    {'message': 'At least one knowledge base is required to enable deployment.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                if conversation_id:
                    conversation_instance = ChatConversation.objects.get(id=conversation_id)
                    conv_data = request.data
                    conv_serializer = ChatConversationSerializer(conversation_instance, data=conv_data, partial=True)
                    if not conv_serializer.is_valid():
                        return Response(conv_serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                    conv_serializer.save()

                    return Response({'message': MESSAGES['success.conversation.setting_updated']}, status=status.HTTP_200_OK)

            except ChatConversation.DoesNotExist as e:
                return Response({'message': MESSAGES['error.conversation_not_found']}, status=status.HTTP_404_NOT_FOUND)

            data = request.data

            if project_instance.is_sa_agent:
                # Handle super admin agent settings

                agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)

                if not agent_map.custom_settings:
                    agent_map.custom_settings = SuperAgentCustomization.objects.create(alias_name=project_instance.name)
                    agent_map.save()

                # Update super agent customization
                if 'is_sharing_enabled' in data:
                    agent_map.custom_settings.is_sharing_enabled = data['is_sharing_enabled']
                if 'is_embedded_enabled' in data:
                    agent_map.custom_settings.is_embedded_enabled = data['is_embedded_enabled']

                agent_map.custom_settings.save()

            else:
                # Handle regular project settings
                project_setting_instance = ProjectSetting.objects.get(project=project_instance)
                feature_instance = Profile.objects.get(id=project_instance.organization.owner)

                if 'is_sharing_enabled' in data and not feature_instance.subscription.can_access_shared_link:
                    return Response({'error': 'Your plan does not have access to Sharing features.'}, status=status.HTTP_403_FORBIDDEN)

                if 'is_embedded_enabled' in data and not feature_instance.subscription.can_access_website:
                    return Response({'error': 'Your plan does not have access to Embed bot features.'}, status=status.HTTP_403_FORBIDDEN)

                if 'mobile_bot_enabled' in data and not feature_instance.subscription.can_access_mobile_app:
                    return Response({'error': 'Your plan does not have access to mobile bot features.'}, status=status.HTTP_403_FORBIDDEN)

                if 'is_conversation_plateform_enabled' in data and not feature_instance.subscription.can_access_conversation_plateform:
                    return Response({'error': 'Your plan does not have access to conversation platform features.'}, status=status.HTTP_403_FORBIDDEN)

                serializer = ProjectSettingSerializer(project_setting_instance, data=data, partial=True)
                if not serializer.is_valid():
                    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                serializer.save()
            external_conversation = []
            if data.get("is_sharing_enabled") is False:
                external_conversation = ChatConversation.objects.filter(project=project_instance, is_external=True, status=ChatConversation.Status.LIVE, channel=ChatConversation.Channel.CHAT_PAGE)

            if data.get("is_embedded_enabled") is False:
                external_conversation = ChatConversation.objects.filter(project=project_instance, is_external=True, status=ChatConversation.Status.LIVE, channel=ChatConversation.Channel.CHAT_BOX)

            if data.get("mobile_bot_enabled") is False:
                external_conversation = ChatConversation.objects.filter(project=project_instance, is_external=True, status=ChatConversation.Status.LIVE, channel=ChatConversation.Channel.MOBILE)

            for conversation in external_conversation:
                conversation.status = ChatConversation.Status.SESSION_OUT
                conversation.save(update_fields=['status'])

            response = {'message': MESSAGES['success.agent.setting_updated']}

            share_link_status = data.get('is_sharing_enabled')

            if share_link_status:
                api_key = ApiKey.objects.create(
                    name=project_instance.name,
                    project=project_instance,
                    api_type=ApiKey.SHARE_CHAT,
                    organization=request.user.profile.last_selected_organization,
                )
                key = encrypt_data(str(api_key.key))
                response = {'message': MESSAGES['success.agent.setting_updated'], 'ref': key}
            elif share_link_status is False:
                api_key = ApiKey.objects.filter(project=project_instance, api_type=ApiKey.SHARE_CHAT, organization=request.user.profile.last_selected_organization).first()
                if api_key:
                    api_key.delete()

                response = {'message': MESSAGES['success.agent.setting_updated']}

            return Response(response, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response(
                {'message': MESSAGES['error.agent_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            print(traceback.format_exc())
            return Response(
                {
                    'error': str(e),
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CitationView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_citation_view_schema
    def post(self, request):
        data = request.data
        serializer = CitationViewSerializers(data=data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        id = serializer.validated_data.get('id')
        file_name = serializer.validated_data.get('file_name')
        file_path = os.path.join(settings.MEDIA_ROOT, f'{str(id)}/{file_name}')
        file_extension = os.path.splitext(file_name)[1].lower()

        # PNG, JPG, JPEG, GIF Handling
        if file_extension in ['.jpg', '.png', '.jpeg', '.gif']:
            return self.handle_image_file(file_extension, file_path, file_name)

        # PDF Handling
        elif file_extension == '.pdf':
            return self.handle_pdf_file(file_path, file_name)

        # Text Handling
        elif file_extension == '.txt':
            return self.handle_text_file(file_path, file_name)

        # Excel Handling
        elif file_extension == '.xlsx':
            return self.handle_excel_file(file_path, file_name)

        # Docx Handling
        elif file_extension == '.docx':
            return self.handle_docx_file(file_path, file_name)

        # CSV Handling
        elif file_extension == '.csv':
            return self.handle_csv_file(file_path, file_name)

        else:
            return Response(
                {'error': 'Unsupported file type'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def handle_image_file(self, file_extension, file_path, file_name):
        content_type = {
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.gif': 'image/gif',
        }.get(file_extension)

        if os.path.exists(file_path):
            response = FileResponse(open(file_path, 'rb'), content_type=content_type)
            response['Content-Disposition'] = f"inline; filename='{file_name}'"
            return response
        else:
            return Response(
                {'error': 'file_not_found.html'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def handle_pdf_file(self, file_path, file_name):
        if os.path.exists(file_path):
            try:
                response = FileResponse(open(file_path, 'rb'), content_type='application/pdf')
                response['Content-Disposition'] = f"inline; filename='{file_name}'"
                return response
            except IOError:
                return Response(
                    {'error': 'Error reading the file.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            return Response(
                {'error': 'file_not_found.html'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def handle_text_file(self, file_path, file_name):
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r') as file:
                    text_content = file.read()
                return Response(
                    {'text_content': text_content, 'file_name': file_name},
                    status=status.HTTP_200_OK,
                )
            except IOError:
                return HttpResponse('Error reading the file.', status=500)
        else:
            return Response(
                {'error': 'file_not_found.html'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def handle_excel_file(self, file_path, file_name):
        if os.path.exists(file_path):
            try:
                response = HttpResponse(open(file_path, 'rb'), content_type='application/xlsx')
                response['Content-Disposition'] = f"attachment; filename='{file_name}'"
                return response
            except IOError:
                return HttpResponse('Error reading the file.', status=500)
        else:
            return Response(
                {'error': 'file_not_found.html'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def handle_docx_file(self, file_path, file_name):
        if os.path.exists(file_path):
            try:
                response = HttpResponse(open(file_path, 'rb'), content_type='application/docx')
                response['Content-Disposition'] = f"attachment; filename='{file_name}'"
                return response
            except IOError:
                return HttpResponse('Error reading the file.', status=500)
        else:
            return Response(
                {'error': 'file_not_found.html'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def handle_csv_file(self, file_path, file_name):
        if os.path.exists(file_path):
            try:
                response = HttpResponse(open(file_path, 'rb'), content_type='application/csv')
                response['Content-Disposition'] = f"attachment; filename='{file_name}'"
                return response
            except IOError:
                return HttpResponse('Error reading the file.', status=500)
        else:
            return Response(
                {'error': 'file_not_found.html'},
                status=status.HTTP_400_BAD_REQUEST,
            )


class ProjectSettingUpdateQAModelView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_update_qamodel_schema
    def get(self, request, project_id, org_id):
        try:
            project_instance = Project.objects.get(id=project_id)
            project_setting_instance = ProjectSetting.objects.get(project=project_instance)

            organization_instance = Organization.objects.get(id=org_id)
            model_ids = [int(key) for key, value in organization_instance.model_status.items() if value == 'enabled']

            if not model_ids:
                return Response(
                    {'error': 'Model not found, please contact admin to buy model'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            model_details = ModelDetails.objects.filter(id__in=model_ids)
            model_dict = {model.id: model for model in model_details}

            model_list = []

            for model_id in model_ids:
                model = model_dict.get(model_id)
                if model:
                    model_list.append(
                        {
                            'model_id': model.id,
                            'model_name': model.name,
                            'model_provider': model.provider,
                        }
                    )

            return Response(
                {'qa_model_id': project_setting_instance.qa_model_id, 'model_list': model_list},
                status=status.HTTP_200_OK,
            )
        except Project.DoesNotExist:
            return Response(
                {'message': MESSAGES['error.agent_not_found']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Organization.DoesNotExist:
            return Response(
                {'message': 'Organization not found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            print('project.views.project_setting_update_qa_model', e)
            return Response({'message': str(e)}, status=status.HTTP_404_NOT_FOUND)

    @patch_project_setting_update_qamodel_schema
    def patch(self, request, project_id, org_id):
        try:
            project_instance = Project.objects.get(id=project_id)
            project_setting_instance = ProjectSetting.objects.get(project=project_instance)

            data = {'qa_model_id': request.data.get('qa_model_id')}

            organization_instance = Organization.objects.get(id=org_id)
            model_ids = [int(key) for key, value in organization_instance.model_status.items() if value == 'enabled']
            # print("type of data = ", type(data['qa_model_id']))
            # print("type of model_list variables = ", type(model_ids[0]))
            # print("................data = ", data)
            if int(data['qa_model_id']) not in model_ids:
                return Response(
                    {'message': 'Invalid model id.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = ProjectSettingSerializer(project_setting_instance, data=data, partial=True)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            serializer.save()
            return Response(
                {'message': 'qa_model_id updated successfully.'},
                status=status.HTTP_200_OK,
            )
        except Project.DoesNotExist:
            return Response(
                {'message': MESSAGES['error.agent_not_exist']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Organization.DoesNotExist:
            return Response(
                {'message': 'Organization not found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            print('project.views.project_setting_update_qa_model', e)
            return Response({'message': str(e)}, status=status.HTTP_404_NOT_FOUND)


class ProjectRenameAndUpdateQaModelView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_rename_and_update_qamodel_schema
    def get(self, request, org_id, project_id):
        try:
            # project name get
            project_instance = Project.objects.get(id=project_id)
            try:
                data_instance = DataSource.objects.filter(project_id=id).first()
                if data_instance and data_instance.type == 'database':
                    is_knowledge_db = True
                else:
                    is_knowledge_db = False
            except Exception as e:
                is_knowledge_db = False

            # qa model get
            project_setting_instance = ProjectSetting.objects.get(project=project_instance)

            organization_instance = Organization.objects.get(id=org_id)
            model_ids = [int(key) for key, value in organization_instance.model_status.items() if value == 'enabled']
            if not model_ids:
                return Response(
                    {'error': 'Model not found, please contact admin to buy model'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            model_details = ModelDetails.objects.filter(id__in=model_ids)
            model_dict = {model.id: model for model in model_details}

            model_list = []

            for model_id in model_ids:
                model = model_dict.get(model_id)
                if model:
                    model_list.append(
                        {
                            'model_id': model.id,
                            'model_name': model.name,
                            'model_provider': model.provider,
                        }
                    )

            return Response(
                {
                    'project_name': project_instance.name,
                    'is_database_connection': is_knowledge_db,
                    'qa_model_id': project_setting_instance.qa_model_id,
                    'model_list': model_list,
                },
                status=status.HTTP_200_OK,
            )
        except Project.DoesNotExist:
            return Response(
                {'message': MESSAGES['error.agent_not_exist']},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Organization.DoesNotExist:
            return Response(
                {'message': 'Organization not found'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            print(traceback.format_exc())
            return Response(
                {
                    'error': str(e),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    @patch_project_rename_and_update_qamodel_schema
    def patch(self, request, org_id, project_id):
        try:
            # Get required instances
            project_instance = Project.objects.get(id=project_id)
            request_user = User.objects.get(email=request.user.email)

            response_message = []

            # Handle name update if present in request
            if 'name' in request.data:
                names_list = Project.objects.filter(organization=project_instance.organization).values_list('name', flat=True)

                # Check if new name already exists
                if request.data['name'] in names_list:
                    return Response(
                        {'error': MESSAGES['create-agent.agent-already-exist']},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                # Update project name
                project_serializer = ProjectSerializer(project_instance, data={'name': request.data['name']}, partial=True)
                if project_serializer.is_valid():
                    project_serializer.save()
                    log_event(
                        project=project_instance,
                        event_type=EventLog.RENAMED,
                        user=request_user,
                        message=f'{project_instance.name} has been renamed',
                    )
                    response_message.append(MESSAGES['setting.agent-renamed-message'])
                else:
                    return Response({'error': project_serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            # Handle qa_model_id update if present in request
            if 'qa_model_id' in request.data:
                project_setting_instance = ProjectSetting.objects.get(project=project_instance)
                organization_instance = Organization.objects.get(id=org_id)

                # Validate model ID
                model_ids = [int(key) for key, value in organization_instance.model_status.items() if value == 'enabled']
                if int(request.data['qa_model_id']) not in model_ids:
                    return Response(
                        {'message': 'Invalid model id.'},
                        status=status.HTTP_404_NOT_FOUND,
                    )

                # Update qa_model_id
                setting_serializer = ProjectSettingSerializer(
                    project_setting_instance,
                    data={'qa_model_id': request.data['qa_model_id']},
                    partial=True,
                )
                if setting_serializer.is_valid():
                    setting_serializer.save()
                    response_message.append('qa_model_id updated successfully.')
                else:
                    return Response(setting_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            # If no valid fields were provided in request
            if not response_message:
                return Response(
                    {'error': 'No valid fields provided for update'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response(
                {'message': 'Updated successfully.'},
                status=status.HTTP_200_OK,
            )

        except Project.DoesNotExist:
            return Response({'error': MESSAGES['error.agent_not_exist']}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            print(traceback.format_exc())
            return Response(
                {
                    'error': str(e),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class ProjectSettingSitemapView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_project_add_sitemap_urls_schema
    def post(self, request, project_id):
        try:
            request_user = request.user
            data = request.data
            serializer = SitemapProjectSerializer(data=data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            project_instance = Project.objects.get(id=serializer.validated_data.get('id'))
            org_instance = project_instance.organization
            bill_instance = Profile.objects.get(id=org_instance.owner)

            if not bill_instance.subscription.can_access_sitemap:
                return Response({'error': 'Your plan does not have access to Sitemap features.'}, status=status.HTTP_403_FORBIDDEN)

            if bill_instance.plan_expiry_at < datetime.now(timezone.utc):
                bill_instance.is_plan_expired = True
                bill_instance.save()

            plan = bill_instance.subscription

            if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and plan.plan_name.name == 'free':
                request.session['url_error'] = MESSAGES.get('plan-expired', '')
                upload_success = request.session.pop('url_error', None)
                return Response(
                    {'success': False, 'error': upload_success},
                    status=status.HTTP_403_FORBIDDEN,
                )

            elif bill_instance.is_plan_expired:
                request.session['url_error'] = MESSAGES.get('plan-expired', '')
                upload_success = request.session.pop('url_error', None)
                return Response(
                    {'success': False, 'error': upload_success},
                    status=status.HTTP_403_FORBIDDEN,
                )
            elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
                return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

            # project_name_instance = Project.objects.get(id=project_id)
            sitemap_urls_instance = DataSource.objects.filter(project=project_instance, type=DataSource.SiteMap)
            sitemap_url_list_names = list(sitemap_urls_instance.values_list('name', flat=True))

            sitemap_list = serializer.validated_data.get('sitemap_key')

            unique_sitemap_list = set([url.get('sitemap') for url in sitemap_list])
            response_list = []
            for sitemap in unique_sitemap_list:
                if sitemap in sitemap_url_list_names:
                    response_list.append({'sitemap_url': sitemap})

            if len(response_list) > 0:
                return Response({'message': response_list}, status=status.HTTP_409_CONFLICT)

            for item in sitemap_list:
                sitemap_instance = DataSource(
                    project=project_instance,
                    data_url=item.get('sitemap', ''),
                    name=item.get('sitemap', ''),
                    type=DataSource.SiteMap,
                    crawled_status='pending',
                    is_fetch_attachments_enabled=False,
                    user=request_user,
                    auto_crawl_time=item.get("url_crawl", "never"),
                )
                sitemap_instance.save()
                log_event(project=project_instance, event_type=EventLog.ADDED, user=request_user, message=f"Sitemap {item.get('sitemap', '')} has been added ", data_source=sitemap_instance)
                # q1_process.delay(data_source_id=sitemap_instance.pk, billing_instance_id=bill_instance.pk, sitemap_urls=item.get('sitemap_urls', []))
                trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=sitemap_instance.pk, billing_instance_id=bill_instance.pk)

            request.session['Upload_success'] = MESSAGES.get('success.sitemap-url-added-succss-msg', '')
            upload_success = request.session.pop('Upload_success', None)

            return Response(
                {'success': True, 'message': upload_success},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProjectSettingS3_Resource(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_aws_s3_schema
    def get(self, request, project_id):
        project_instance = Project.objects.get(id=project_id)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)
        if datetime.now(timezone.utc) > bill_instance.plan_expiry_at:
            bill_instance.is_plan_expired = True
            bill_instance.save()

        output_data = {
            'is_plan_expired': bill_instance.is_plan_expired,
            'can_attach': bill_instance.subscription.can_show_attachments,
        }

        return Response(output_data, status=status.HTTP_200_OK)

    @post_project_setting_aws_s3_schema
    def post(self, request, project_id):
        """
        post method for creation the aws s3 resource fromthe knowledge base
        """
        try:
            request_user = request.user
            data = request.data
            serializer = S3ProjectSerializer(data=data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            project_instance = Project.objects.get(id=serializer.validated_data.get('id'))
            org_instance = project_instance.organization
            bill_instance = Profile.objects.get(id=org_instance.owner)
            is_update_auto_crawl = serializer.validated_data.get("is_update_auto_crawl", False)

            if not bill_instance.subscription.can_access_amazon_s3:
                return Response({'error': 'Your plan does not have access to Amazon S3 features.'}, status=status.HTTP_403_FORBIDDEN)

            if bill_instance.plan_expiry_at < datetime.now(timezone.utc):
                bill_instance.is_plan_expired = True
                bill_instance.save()

            plan = bill_instance.subscription

            if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and plan.plan_name.name == 'free':
                request.session['url_error'] = MESSAGES.get('plan-expired', '')
                upload_success = request.session.pop('url_error', None)
                return Response(
                    {'success': False, 'error': upload_success},
                    status=status.HTTP_403_FORBIDDEN,
                )

            elif bill_instance.is_plan_expired:
                request.session['url_error'] = MESSAGES.get('plan-expired', '')
                upload_success = request.session.pop('url_error', None)
                return Response(
                    {'success': False, 'error': upload_success},
                    status=status.HTTP_403_FORBIDDEN,
                )
            elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
                return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

            aws_urls_instance = DataSource.objects.filter(project=project_instance, type=DataSource.AWS_S3)
            aws_url_list_names = list(aws_urls_instance.values_list('name', flat=True))

            aws_keys_list = serializer.validated_data.get('aws_keys')

            if aws_keys_list:
                res = extract_and_load_from_s3(aws_keys_list=aws_keys_list, project_instance=project_instance, request_user=request_user, bill_instance=bill_instance, aws_url_list_names=aws_url_list_names, is_update_auto_crawl=is_update_auto_crawl)
                if res["status"] == "skipped":
                    return Response(
                        {'success': True, 'message': "No new files found — all the files are already processed."},
                        status=status.HTTP_200_OK,
                    )
                return Response({'success': True, 'message': res["message"], "added": res.get("added"), "skipped": res.get("skipped")}, status=status.HTTP_200_OK)
            request.session['Upload_success'] = MESSAGES.get('success.aws-s3-success-msg', '')
            upload_success = request.session.pop('Upload_success', None)

            return Response(
                {'success': True, 'message': upload_success},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ProjectSettingPrompts(APIView):
    # permission_classes = [IsAuthenticated, IsMainPlatformUser]
    # authentication_classes = [MainPlatformJWTAuthentication]

    @get_project_setting_prompt_schema
    def get(self, request, project_id):
        try:
            project_instance = Project.objects.get(id=project_id)
            project_setting_instance = ProjectSetting.objects.get(project=project_instance)
        except (Project.DoesNotExist, ProjectSetting.DoesNotExist):
            return Response({"error": "Agent not found"}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProjectSettingChatbotConversationSerializer(project_setting_instance)
        context_prompt = serializer.data.get('context_prompt', {})

        if isinstance(context_prompt, list):
            context_prompt = {"prompt": context_prompt, "heading": ""}
        elif isinstance(context_prompt, dict):
            context_prompt.setdefault('prompt', [])
            context_prompt.setdefault('heading', "")
        else:
            context_prompt = {"prompt": [], "heading": ""}

        if isinstance(context_prompt, list):
            context_prompt = {"prompt": context_prompt, "heading": ""}

        return Response({'is_context_prompt_enabled': serializer.data.get('is_context_prompt_enabled'), 'context_prompt': context_prompt.get('prompt', []), 'heading': context_prompt.get('heading', "")}, status=status.HTTP_200_OK)

    @post_project_setting_prompt_schema
    def post(self, request, project_id):
        try:
            project = Project.objects.get(id=project_id)
            project_setting = ProjectSetting.objects.get(project=project)
        except (Project.DoesNotExist, ProjectSetting.DoesNotExist):
            return Response({"error": "Project or settings not found"}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProjectSettingChatbotConversationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        project_setting.context_prompt = serializer.validated_data.get("context_prompt", {})
        project_setting.save()

        return Response({"message": "Context prompt added successfully"}, status=status.HTTP_201_CREATED)

    @patch_project_setting_prompt_schema
    def patch(self, request, project_id):
        try:
            project = Project.objects.get(id=project_id)
            project_setting = ProjectSetting.objects.get(project=project)
        except (Project.DoesNotExist, ProjectSetting.DoesNotExist):
            return Response({"error": "Agent not found"}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProjectSettingChatbotConversationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        project_setting.is_context_prompt_enabled = serializer.validated_data.get('is_context_prompt_enabled', project_setting.is_context_prompt_enabled)
        project_setting.save()

        return Response({"message": "Agent Setting Updated"}, status=status.HTTP_200_OK)

    @delete_project_setting_prompt_schema
    def delete(self, request, project_id):
        try:
            prompt_index = int(request.query_params.get("index"))
        except (TypeError, ValueError):
            return Response({"error": "Invalid index parameter"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            project_instance = Project.objects.get(id=project_id)
            project_setting = ProjectSetting.objects.get(project=project_instance)
        except (Project.DoesNotExist, ProjectSetting.DoesNotExist):
            return Response({"error": "Agent not found"}, status=status.HTTP_404_NOT_FOUND)

        context = project_setting.context_prompt or {}
        if isinstance(context, list):
            context = {"prompt": context, "heading": ""}

        prompt_list = context.get('prompt', [])

        if isinstance(prompt_list, list) and 0 <= prompt_index < len(prompt_list):
            prompt_list.pop(prompt_index)
            context['prompt'] = prompt_list
            project_setting.context_prompt = context
            project_setting.save()
            return Response({"message": "Deleted Successfully"}, status=status.HTTP_200_OK)
        else:
            return Response({"error": "Index out of range or prompt is not a list"}, status=status.HTTP_400_BAD_REQUEST)
