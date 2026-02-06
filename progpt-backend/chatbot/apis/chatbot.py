import os
import mimetypes
import ast
import tldextract
from rest_framework.response import Response
from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.views import APIView
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.db.models import Q
from datetime import datetime, timezone
import traceback
import threading
from notifications.models import LeadNotification
from progpt_backend.custom_permissions import IsMainPlatformUser

# from openai import ChatOpenAI
import re
from typing import List, Dict
import json

from progpt_backend.utils import get_response_messages
from chatbot.swagger import (
    get_embed_chatbot_schema,
    post_embed_chatbot_schema,
    get_chatbot_component,
    post_embed_chat_response_schema,
    get_embed_leads_schema,
    post_embed_leads_schema,
)
from chatbot.models import ChatConversation, ChatMessage, LeadUser, ProjectLead
from chatbot.serializers import (
    EmbedChatbotSerializer,
    ChatConversationSerializer,
    ChatMessageSerializer,
    LeadFormSerializer,
    # LeadCollectionSerializer,
)
from projects.models import Project, ProjectSetting, DataSource, ProjectMember, ProjectMcpBinding
from accounts.models import Profile, PlansAndFeature
from progpt_backend.common_langcain_qa import (
    generate_custom_prompt,
    greeting,
    chat_langchain,
    generate_prompt,
    retrieval_qa_chain,
    get_response_from_db,
    handle_query,
    format_query_response,
    CONNECTION_STRING,
    embedding_object,
)
from langchain.prompts import ChatPromptTemplate
from langchain.prompts.chat import SystemMessagePromptTemplate
from progpt_backend.aws import S3
from progpt_backend.common_langraph import initiate_graph

from langchain_openai import AzureChatOpenAI, ChatOpenAI

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from django.db.transaction import on_commit
from threading import Thread
from langchain_community.vectorstores.pgvector import PGVector
from chatbot.consumers.web_utils import get_llm
from super_admin.models import SuperAgentMap, SuperAgentCustomization

s3_instance = S3()

MESSAGES = get_response_messages()


def get_retriever(project_id, model_id):

    embedding = embedding_object(model_id=model_id)

    vector_store = PGVector(
        connection_string=CONNECTION_STRING,
        collection_name=project_id,
        embedding_function=embedding,
    )

    return vector_store.as_retriever(search_kwargs={"k": 20})


class EmbedChatbotView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def normalize_embedded_websites(self, embedded_websites, embed_data):
        normalized_embedded_websites = []
        if isinstance(embed_data, list):
            embed_data = {}
        # Convert string URLs to dicts with chatbot dimension fallback
        for entry in embedded_websites:
            if isinstance(entry, dict) and entry.get("url"):
                normalized_embedded_websites.append(entry)
            elif isinstance(entry, str):  # old format
                normalized_embedded_websites.append(
                    {
                        "url": entry,
                        "width": embed_data.get("width", [500, "px"])[0],
                        "height": embed_data.get("height", [500, "px"])[0],
                        "width_type": embed_data.get("width", [500, "px"])[1],
                        "height_type": embed_data.get("height", [500, "px"])[1],
                        "web_position_x": embed_data.get("position_x", 0),
                        "web_position_y": embed_data.get("position_y", 0),
                    }
                )
        return normalized_embedded_websites

    def normalize_embedded_mobile_app(self, embedded_app, embed_data):
        normalized_embedded_app = []

        if isinstance(embed_data, list):
            embed_data = {}
        # Convert string URLs to dicts with chatbot dimension fallback
        for entry in embedded_app:
            if isinstance(entry, dict) and entry.get("app_name"):
                normalized_embedded_app.append(entry)
            elif isinstance(entry, str):  # old format
                normalized_embedded_app.append({"app_name": entry, "width": embed_data.get("width", 500), "height": embed_data.get("height", 500), "mobile_position_x": embed_data.get("position_x", 0), "mobile_position_y": embed_data.get("position_y", 0)})
        return normalized_embedded_app

    def get_primary_domain(self, url):
        extracted = tldextract.extract(url)
        # extracted returns: subdomain, domain, suffix
        primary_domain = f"{extracted.domain}.{extracted.suffix}"
        return primary_domain

    @get_embed_chatbot_schema
    def get(self, request, id):
        try:
            project_instance = Project.objects.get(id=id)
            project_title = project_instance.name

            # Handle super admin agents
            if project_instance.is_sa_agent:
                if not project_instance.is_active:
                    return Response({'error': 'Project not found.'}, status=status.HTTP_400_BAD_REQUEST)

                try:
                    agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)
                    custom_settings = agent_map.custom_settings
                    embedded_websites_raw = custom_settings.embedded_website or []
                    mobile_app_raw = custom_settings.embed_app_name or []

                    embedded_websites = self.normalize_embedded_websites(embedded_websites_raw, {})
                    embedded_mobile_app = self.normalize_embedded_mobile_app(mobile_app_raw, {})

                except SuperAgentMap.DoesNotExist:
                    embedded_websites = []
                    embedded_mobile_app = []

                # Use default values for super admin agents
                data_output = {
                    'project_title': project_title,
                    'user': request.user.username,
                    'brand_logo': None,
                    'project_id': id,
                    'brand_color': None,
                    'back_img': None,
                    'prompt': ('Send a message',),
                    'citation_view': False,
                    'branding': False,
                    'MEDIA_URL': settings.MEDIA_URL,
                    'is_collecting_leads': False,
                    'embedded_website': embedded_websites,
                    'mobile_app_data': embedded_mobile_app,
                }
            else:
                # Handle regular projects
                user_experience = ProjectSetting.objects.get(project=project_instance)

                embed_data = user_experience.chatbot_dimension_data
                brand_logo = user_experience.logo_image_url
                brand_color = user_experience.theme_color
                back_img = user_experience.background_image_url
                prompt_data = (user_experience.custom_prompt,)
                is_collecting_leads = user_experience.is_collecting_leads

                static_keyword = '/media/'
                media_url = settings.MEDIA_URL

                # Extract relative path for brand logo
                relative_path = None
                if brand_logo is not None:
                    static_index = brand_logo.find(static_keyword)
                    if static_index != -1:
                        relative_path = brand_logo[static_index + len(static_keyword) :]

                # Extract relative path for background image
                back_path = None
                if back_img is not None:
                    static_index = back_img.find(static_keyword)
                    if static_index != -1:
                        back_path = back_img[static_index + len(static_keyword) :]

                embedded_websites_raw = user_experience.embedded_website or []

                embedded_websites = self.normalize_embedded_websites(embedded_websites_raw, embed_data)

                mobile_app_raw = user_experience.embed_app_name or []
                embedded_mobile_app = self.normalize_embedded_mobile_app(mobile_app_raw, user_experience.mobile_bot_dimension)

                data_output = {
                    'project_title': project_title,
                    'user': request.user.username,
                    'brand_logo': relative_path,
                    'project_id': id,
                    'brand_color': brand_color,
                    'back_img': back_path,
                    'prompt': prompt_data,
                    'citation_view': user_experience.is_citation_show_enabled,
                    'branding': user_experience.is_progpt_branding_enabled,
                    'MEDIA_URL': media_url,
                    'is_collecting_leads': is_collecting_leads,
                    'embedded_website': embedded_websites,
                    'mobile_app_data': embedded_mobile_app,
                }

            return Response(data_output, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response(
                {'error': 'Project not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'error': 'Project settings not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response(
                {'error': f'An unexpected error occurred: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @post_embed_chatbot_schema
    def post(self, request):
        serializer = EmbedChatbotSerializer(data=request.data)
        if serializer.is_valid():
            project_id = serializer.validated_data['id']
            action = serializer.validated_data.get('action', 'add')

            try:
                project_instance = Project.objects.get(id=project_id)

                has_datasources = DataSource.objects.filter(project=project_instance).exists()
                has_mcp_enabled = ProjectMcpBinding.objects.filter(project=project_instance, is_enabled=True).exists()

                if not has_datasources and not has_mcp_enabled:
                    return Response(
                        {'message': 'At least one knowledge base is required to enable deployment.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                # Handle super admin agents
                if project_instance.is_sa_agent:
                    if not project_instance.is_active:
                        return Response({'error': 'Project not found.'}, status=status.HTTP_400_BAD_REQUEST)

                    agent_map = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization)

                    if not agent_map.custom_settings:
                        agent_map.custom_settings = SuperAgentCustomization.objects.create(alias_name=project_instance.name)
                        agent_map.save()

                    # Handle embedded website operations for super admin agents
                    if 'embedded_website' in serializer.validated_data:
                        return self._handle_embedded_website(serializer, agent_map.custom_settings, project_id, action)
                    elif 'mobile_apps' in serializer.validated_data:
                        return self._handle_mobile_app_config(serializer, agent_map.custom_settings, project_id, action)
                else:
                    # Handle regular projects
                    user_experience = ProjectSetting.objects.get(project=project_instance)

                    # Handle embedded website operations
                    if 'embedded_website' in serializer.validated_data:
                        return self._handle_embedded_website(serializer, user_experience, project_id, action)

                    # Handle mobile app name operations
                    elif 'mobile_apps' in serializer.validated_data:
                        return self._handle_mobile_app_config(serializer, user_experience, project_id, action)

                    else:
                        return Response({'error': 'Either embedded_website or mobile_apps must be provided'}, status=status.HTTP_400_BAD_REQUEST)

            except Project.DoesNotExist:
                return Response({'error': 'Project not found.'}, status=status.HTTP_404_NOT_FOUND)
            except ProjectSetting.DoesNotExist:
                return Response({'error': 'User experience settings not found.'}, status=status.HTTP_404_NOT_FOUND)
            except DataSource.DoesNotExist:
                return Response(
                    {'message': 'Data source does not exist for this agent'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            except Exception as e:
                return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def _handle_embedded_website(self, serializer, user_experience, project_id, action):
        """Handle embedded website operations (add, update, delete)"""
        embedded_websites = serializer.validated_data.get('embedded_website', [])
        if action == 'add':
            return self._add_embedded_websites(embedded_websites, user_experience, project_id)

        elif action == 'update':
            return self._update_embedded_websites(embedded_websites, user_experience, project_id)

        else:
            return Response({'error': 'Invalid action specified'}, status=status.HTTP_400_BAD_REQUEST)

    def _handle_mobile_app_config(self, serializer, user_experience, project_id, action):
        """Handle mobile app configuration operations (add, update, delete)"""
        mobile_apps = serializer.validated_data.get('mobile_apps', [])

        if action == 'add':
            return self._add_mobile_apps(mobile_apps, user_experience, project_id)

        elif action == 'update':
            return self._update_mobile_apps(mobile_apps, user_experience, project_id)

        else:
            return Response({'error': 'Invalid action specified'}, status=status.HTTP_400_BAD_REQUEST)

    def _add_embedded_websites(self, new_websites, user_experience, project_id):
        """Add new embedded website configurations"""
        if not new_websites:
            return Response({'error': 'embedded_website array cannot be empty for add action'}, status=status.HTTP_400_BAD_REQUEST)

        primary_domains = []
        # Validate each website config
        for website in new_websites:
            is_sub_domain_enabled = website.get('is_sub_domain_enabled', False)
            if not self._validate_website_config(website):
                return Response({'error': f'Invalid website configuration: {website}'}, status=status.HTTP_400_BAD_REQUEST)

            if is_sub_domain_enabled:
                primary_domain = self.get_primary_domain(website.get('url', ''))
                primary_domains.append(primary_domain)

        existing_configs = user_experience.embedded_website or []
        user_experience.embedded_website = new_websites

        if is_sub_domain_enabled:
            user_experience.sub_domain = primary_domains
        user_experience.save()

        return Response({'success': True, 'message': f'{len(new_websites)} website(s) added successfully', 'project_id': project_id, 'added_websites': new_websites, 'total_websites': len(existing_configs)}, status=status.HTTP_200_OK)

    def _update_embedded_websites(self, updated_websites, user_experience, project_id):
        """Update embedded website configurations by replacing the entire array"""
        if not isinstance(updated_websites, list):
            return Response({'error': 'embedded_website must be an array'}, status=status.HTTP_400_BAD_REQUEST)

        # Validate each website config
        primary_domains = []
        for website in updated_websites:
            is_sub_domain_enabled = website.get('is_sub_domain_enabled', False)
            if not self._validate_website_config(website):
                return Response({'error': f'Invalid website configuration: {website}'}, status=status.HTTP_400_BAD_REQUEST)

            if is_sub_domain_enabled:
                primary_domain = self.get_primary_domain(website.get('url', ''))
                primary_domains.append(primary_domain)

        # Replace entire embedded_website array
        user_experience.embedded_website = updated_websites
        if is_sub_domain_enabled:
            user_experience.sub_domain = primary_domains
        user_experience.save()

        return Response({'success': True, 'message': 'Embedded websites updated successfully', 'project_id': project_id, 'updated_websites': updated_websites, 'total_websites': len(updated_websites)}, status=status.HTTP_200_OK)

    def _add_mobile_apps(self, new_apps, user_experience, project_id):
        """Add new mobile app configurations"""
        if not new_apps:
            return Response({'error': 'mobile_apps array cannot be empty for add action'}, status=status.HTTP_400_BAD_REQUEST)

        # Validate each app config
        for app in new_apps:
            if not self._validate_mobile_app_config(app):
                return Response({'error': f'Invalid mobile app configuration: {app}'}, status=status.HTTP_400_BAD_REQUEST)

        existing_configs = user_experience.embed_app_name or []

        # Add new apps to existing ones
        # existing_configs.extend(new_apps)

        user_experience.embed_app_name = new_apps
        user_experience.save()

        return Response({'success': True, 'message': f'{len(new_apps)} mobile app(s) added successfully', 'project_id': project_id, 'added_apps': new_apps, 'total_apps': len(existing_configs)}, status=status.HTTP_200_OK)

    def _update_mobile_apps(self, updated_apps, user_experience, project_id):
        """Update mobile app configurations by replacing the entire array"""
        if not isinstance(updated_apps, list):
            return Response({'error': 'mobile_apps must be an array'}, status=status.HTTP_400_BAD_REQUEST)

        # Validate each app config
        for app in updated_apps:
            if not self._validate_mobile_app_config(app):
                return Response({'error': f'Invalid mobile app configuration: {app}'}, status=status.HTTP_400_BAD_REQUEST)

        # Replace entire mobile_app_configs array
        user_experience.embed_app_name = updated_apps
        user_experience.save()

        return Response({'success': True, 'message': 'Mobile apps updated successfully', 'project_id': project_id, 'updated_apps': updated_apps, 'total_apps': len(updated_apps)}, status=status.HTTP_200_OK)

    def _validate_website_config(self, website_config):
        """Validate website configuration"""
        required_fields = ['url', 'width', 'height', 'web_position_x', 'web_position_y']

        if not isinstance(website_config, dict):
            return False

        for field in required_fields:
            if field not in website_config:
                return False

        return True

    def _validate_mobile_app_config(self, app_config):
        """Validate mobile app configuration"""
        required_fields = ['app_name', 'width', 'height', 'mobile_position_x', 'mobile_position_y']

        if not isinstance(app_config, dict):
            return False

        for field in required_fields:
            if field not in app_config:
                return False

        return True

    def _handle_sa_embedded_website(self, serializer, custom_settings, project_id, action):
        """Handle embedded website operations for super admin agents"""
        embedded_websites = serializer.validated_data.get('embedded_website', [])
        if action == 'add':
            return self._add_sa_embedded_websites(embedded_websites, custom_settings, project_id)
        elif action == 'update':
            return self._update_sa_embedded_websites(embedded_websites, custom_settings, project_id)
        else:
            return Response({'error': 'Invalid action specified'}, status=status.HTTP_400_BAD_REQUEST)

    def _handle_sa_mobile_app_config(self, serializer, custom_settings, project_id, action):
        """Handle mobile app configuration operations for super admin agents"""
        mobile_apps = serializer.validated_data.get('mobile_apps', [])
        if action == 'add':
            return self._add_sa_mobile_apps(mobile_apps, custom_settings, project_id)
        elif action == 'update':
            return self._update_sa_mobile_apps(mobile_apps, custom_settings, project_id)
        else:
            return Response({'error': 'Invalid action specified'}, status=status.HTTP_400_BAD_REQUEST)

    def _add_sa_embedded_websites(self, new_websites, custom_settings, project_id):
        """Add new embedded website configurations for super admin agents"""
        if not new_websites:
            return Response({'error': 'embedded_website array cannot be empty for add action'}, status=status.HTTP_400_BAD_REQUEST)

        for website in new_websites:
            if not self._validate_website_config(website):
                return Response({'error': f'Invalid website configuration: {website}'}, status=status.HTTP_400_BAD_REQUEST)

        if not custom_settings.mobile_embed_config:
            custom_settings.mobile_embed_config = {}
        custom_settings.mobile_embed_config['embedded_website'] = new_websites
        custom_settings.save()

        return Response({'success': True, 'message': f'{len(new_websites)} website(s) added successfully', 'project_id': project_id, 'added_websites': new_websites}, status=status.HTTP_200_OK)

    def _update_sa_embedded_websites(self, updated_websites, custom_settings, project_id):
        """Update embedded website configurations for super admin agents"""
        if not isinstance(updated_websites, list):
            return Response({'error': 'embedded_website must be an array'}, status=status.HTTP_400_BAD_REQUEST)

        for website in updated_websites:
            if not self._validate_website_config(website):
                return Response({'error': f'Invalid website configuration: {website}'}, status=status.HTTP_400_BAD_REQUEST)

        if not custom_settings.mobile_embed_config:
            custom_settings.mobile_embed_config = {}
        custom_settings.mobile_embed_config['embedded_website'] = updated_websites
        custom_settings.save()

        return Response({'success': True, 'message': 'Embedded websites updated successfully', 'project_id': project_id, 'updated_websites': updated_websites}, status=status.HTTP_200_OK)

    def _add_sa_mobile_apps(self, new_apps, custom_settings, project_id):
        """Add new mobile app configurations for super admin agents"""
        if not new_apps:
            return Response({'error': 'mobile_apps array cannot be empty for add action'}, status=status.HTTP_400_BAD_REQUEST)

        for app in new_apps:
            if not self._validate_mobile_app_config(app):
                return Response({'error': f'Invalid mobile app configuration: {app}'}, status=status.HTTP_400_BAD_REQUEST)

        if not custom_settings.mobile_embed_config:
            custom_settings.mobile_embed_config = {}
        custom_settings.mobile_embed_config['mobile_apps'] = new_apps
        custom_settings.save()

        return Response({'success': True, 'message': f'{len(new_apps)} mobile app(s) added successfully', 'project_id': project_id, 'added_apps': new_apps}, status=status.HTTP_200_OK)

    def _update_sa_mobile_apps(self, updated_apps, custom_settings, project_id):
        """Update mobile app configurations for super admin agents"""
        if not isinstance(updated_apps, list):
            return Response({'error': 'mobile_apps must be an array'}, status=status.HTTP_400_BAD_REQUEST)

        for app in updated_apps:
            if not self._validate_mobile_app_config(app):
                return Response({'error': f'Invalid mobile app configuration: {app}'}, status=status.HTTP_400_BAD_REQUEST)

        if not custom_settings.mobile_embed_config:
            custom_settings.mobile_embed_config = {}
        custom_settings.mobile_embed_config['mobile_apps'] = updated_apps
        custom_settings.save()

        return Response({'success': True, 'message': 'Mobile apps updated successfully', 'project_id': project_id, 'updated_apps': updated_apps}, status=status.HTTP_200_OK)

    def delete(self, request):
        """Delete specific URLs from embedded_website list"""
        try:
            project_id = request.query_params.get('project_id')
            device = request.query_params.get("device")
            org_id = request.query_params.get("org_id")

            if not project_id:
                return Response({'error': 'project_id is required'}, status=status.HTTP_400_BAD_REQUEST)
            try:
                project_instance = Project.objects.get(id=project_id)
                if project_instance.is_sa_agent:
                    if not project_instance.is_active:
                        return Response({'error': 'Project not found.'}, status=status.HTTP_400_BAD_REQUEST)

                    user_experience = SuperAgentMap.objects.get(agent=project_instance, assigned_orgs_id=org_id).custom_settings
                else:
                    user_experience = ProjectSetting.objects.get(project=project_instance)
            except (Project.DoesNotExist, ProjectSetting.DoesNotExist):
                return Response({'error': 'Project or settings not found'}, status=status.HTTP_404_NOT_FOUND)

            # Get current embedded websites
            if device in ['app']:
                app_to_delete = request.query_params.get('apps', [])
                current_app = user_experience.embed_app_name or []
                updated_app = [app for app in current_app if (isinstance(app, dict) and app.get('app_name') not in app_to_delete) or (isinstance(app, str) and app not in app_to_delete)]
                user_experience.embed_app_name = updated_app
                user_experience.save()
                return Response({'success': True, 'message': 'Successfully removed', 'project_id': project_id, 'remaining_app': updated_app}, status=status.HTTP_200_OK)
            else:
                urls_to_delete = request.query_params.get('urls', [])
                current_websites = user_experience.embedded_website or []

                # Filter out URLs to delete
                updated_websites = [website for website in current_websites if (isinstance(website, dict) and website.get('url') not in urls_to_delete) or (isinstance(website, str) and website not in urls_to_delete)]

                user_experience.embedded_website = updated_websites
                user_experience.save()

                return Response({'success': True, 'message': 'Successfully removed', 'project_id': project_id, 'remaining_websites': updated_websites}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@method_decorator(
    cache_control(no_cache=True, must_revalidate=True, no_store=True),
    name='dispatch',
)
@method_decorator(csrf_exempt, name='dispatch')
class ConversationListView(APIView):

    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_chatbot_component
    def get(self, request, id):

        try:
            project_instance = Project.objects.get(id=id)
        except Project.DoesNotExist:
            return Response({'error': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)
        is_project_member = ProjectMember.objects.filter(project=project_instance, user=request.user.profile, invitation_accepted=True).first()
        if not is_project_member:
            return Response({'error': MESSAGES['error.agent.access_denied']}, status=status.HTTP_403_FORBIDDEN)
        user_find = request.query_params.get('selected_value', None)

        if user_find == 'Anonymous':
            conversations = ChatConversation.objects.filter(project=project_instance, name_show=user_find, is_external=False).order_by('-updated_at')
        elif user_find == 'Team Members':
            conversations = ChatConversation.objects.filter(project=project_instance, is_external=False).exclude(name_show='Anonymous').order_by('-updated_at')
        elif user_find == 'All':
            conversations = ChatConversation.objects.filter(project=project_instance, is_external=False).order_by('-updated_at')
        else:
            conversations = ChatConversation.objects.filter(project=project_instance, is_external=False).order_by('-updated_at')

        if project_instance.is_sa_agent:

            super_agent_map = SuperAgentMap.objects.filter(agent=project_instance, assigned_orgs=request.user.profile.last_selected_organization).order_by('-assigned_at').first()

            if not super_agent_map:
                return Response({'error': 'Super agent not assigned to this organization'}, status=status.HTTP_400_BAD_REQUEST)

            if hasattr(request.user, 'profile') and request.user.profile and request.user.profile.last_selected_organization:
                conversations = conversations.filter(organization=request.user.profile.last_selected_organization, super_agent_map=super_agent_map)
            else:
                return Response({'error': 'User profile or organization not found'}, status=status.HTTP_400_BAD_REQUEST)

        if is_project_member.role not in [ProjectMember.ORG_OWNER, ProjectMember.ORG_ADMIN, ProjectMember.PROJECT_ADMIN]:
            conversations = conversations.filter(user=request.user)

        user = request.user
        data = Profile.objects.get(user=user)
        profile_img = data.profile_image_url
        static_keyword = '/media'

        if profile_img:
            static_index = profile_img.find(static_keyword)
            if static_index != -1:
                profile_path = profile_img[static_index + len(static_keyword) :]
            else:
                profile_path = None
        else:
            profile_path = None

        profile_user = data.user
        first_name = profile_user.first_name
        name_get = profile_user.username
        boolean_length = len(first_name) > 6
        data_output = {
            'title': 'Ask Now - ProGPT',
            'project_id': id,
            'profile': profile_path,
            'name_get': name_get,
            'conversations': list(conversations.values()),
            'firstName': first_name[0].upper(),
            'heading': str(project_instance.id),
            'boolean_length': boolean_length,
            'MEDIA_URL': settings.MEDIA_URL,
        }

        return Response(data_output, status=status.HTTP_200_OK)


class EmbedChatResponse(APIView):

    def get(self, request):
        conversation_id = request.query_params.get('conversation_id')
        if not conversation_id:
            return Response({'error': 'conversation_id is required'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            chats = ChatMessage.objects.filter(conversation__id=conversation_id).order_by('created_at') if conversation_id else None
            updated_chat_list = []
            if chats:
                chat_list = list(chats.values())
                for chat in chat_list:
                    bot_message = chat['bot_message']
                    if bot_message:
                        bot_message_dict = ast.literal_eval(bot_message)
                        data_source_id = bot_message_dict.get('data_source_id', '')
                        image_url = bot_message_dict.get('image_url', '')
                        csv_url = bot_message_dict.get('csv_url', '')
                        if image_url:
                            mime_type, _ = mimetypes.guess_type(image_url)
                            profile_path = s3_instance.presigned_url(image_url, 'projects', 'inline', mime_type)
                            bot_message_dict['image_url'] = profile_path
                        else:
                            bot_message_dict['image_url'] = ''
                        if csv_url:
                            mime_type, _ = mimetypes.guess_type(csv_url)
                            profile_path = s3_instance.presigned_url(csv_url, 'projects', 'inline', mime_type)
                            bot_message_dict['csv_url'] = profile_path
                        else:
                            bot_message_dict['csv_url'] = ''

                        if data_source_id:
                            data_source_id = bot_message_dict['data_source_id']
                            try:
                                data_instance = DataSource.objects.get(id=data_source_id)
                                data_source_type = data_instance.type
                                if data_instance.type == DataSource.Uploads:
                                    source = os.path.basename(bot_message_dict['citation'])
                                    mime_type, _ = mimetypes.guess_type(source)
                                    profile_path = s3_instance.presigned_url(f'{conversation_id}/{source}', 'projects', 'inline', mime_type)
                                    bot_message_dict['file_name'] = source
                                    bot_message_dict['file_url'] = profile_path
                                else:
                                    bot_message_dict['file_name'] = bot_message_dict['citation']
                                    bot_message_dict['file_url'] = bot_message_dict['citation']
                                if data_source_type in [DataSource.AWS_S3, DataSource.OneDrive, DataSource.GoogleDrive]:
                                    bot_message_dict['citation'] = None
                            except DataSource.DoesNotExist:
                                data_instance = None
                                bot_message_dict['citation'] = None

                        chat['bot_message'] = bot_message_dict

                    # Process attachment URLs
                    attachment_urls = chat.get('attachment_urls', [])
                    if attachment_urls:
                        presigned_attachments = []
                        for attachment_url in attachment_urls:
                            filename = os.path.basename(attachment_url)
                            mime_type, _ = mimetypes.guess_type(filename)
                            presigned_url = s3_instance.presigned_url(profile_img=None, filepath=None, content_disposition='inline', content_type=mime_type, key=attachment_url)
                            presigned_attachments.append({'url': presigned_url, 'filename': filename})
                        chat['attachment_urls'] = presigned_attachments
                    else:
                        chat['attachment_urls'] = []

                    updated_chat_list.append(chat)
            return Response({'chats': updated_chat_list}, status=status.HTTP_200_OK)
        except ChatConversation.DoesNotExist:
            return Response({'error': 'Conversation not found'}, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response(
                {"message": f"Failed to save conversation: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @post_embed_chat_response_schema
    def post(self, request):
        data = request.data
        project_id = data.get('id')
        conversation_id = data.get('conversation_id', None)
        user_agent_string = request.META.get('HTTP_USER_AGENT', '')

        try:
            project_instance = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return Response({"message": "Project not found"}, status=status.HTTP_404_NOT_FOUND)

        try:
            project_setting_instance = ProjectSetting.objects.get(project=project_instance)
        except ProjectSetting.DoesNotExist:
            return Response({"message": "Project settings not found"}, status=status.HTTP_404_NOT_FOUND)

        project_app_name = project_setting_instance.embed_app_name

        if user_agent_string not in [project_app_name] and not project_setting_instance.is_embedded_enabled:
            return Response({"message": "Embed bot is not enabled"}, status=status.HTTP_404_NOT_FOUND)
        elif user_agent_string in [project_app_name] and not project_setting_instance.mobile_bot_enabled:
            return Response({"message": "Mobile bot is not enabled"}, status=status.HTTP_404_NOT_FOUND)

        lead_id = data.get('lead_id')
        users_email = project_instance.user.email
        is_collecting_leads = project_setting_instance.is_collecting_leads

        if is_collecting_leads and lead_id:
            try:
                lead_user = LeadUser.objects.get(id=lead_id)
                project_lead_instance, created = ProjectLead.objects.get_or_create(lead=lead_user, project_id=project_id)
                if conversation_id:
                    exists = ChatConversation.objects.filter(id=conversation_id, project_lead=project_lead_instance, status=ChatConversation.Status.LIVE).exists()
                    if not exists:
                        conversation_id = None
                else:
                    conversation_id = ChatConversation.objects.filter(project_lead=project_lead_instance, status=ChatConversation.Status.LIVE).order_by('-created_at').values_list('id', flat=True).first()

                # project_lead_instance, _ = ProjectLead.objects.get_or_create(lead_id=lead_id, project_id=project_id)
                # conversation_id = getattr(project_lead_instance, 'chat_conversation_id', None)  # Todo:lead update
            except Exception as e:
                return Response(
                    {'error': 'Lead id not found.', 'error-details': str(e)},
                    status=status.HTTP_404_NOT_FOUND,
                )

        # citation_value = project_citation.citation
        user_instance = User.objects.get(email=users_email)
        bill_instance = Profile.objects.get(id=project_instance.organization.owner)
        try:
            user_experience_inst = ProjectSetting.objects.get(project=project_instance) if project_instance is not None else None
            is_memory = user_experience_inst.is_memorization_enabled
        except Exception as e:
            # Redirect to the login screen if the project name does not exist
            return Response(
                {
                    'message': MESSAGES['chat.no-response'],
                    'unique_id': '',
                    'status': '401',
                    'toaster_msg': MESSAGES['chat.user-not-found'],
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )
        query = data.get('user_message')
        new_query = data.get('user_message')
        if request.user.is_authenticated:
            user_instance = User.objects.get(email=request.user.email)
            data = Profile.objects.get(user=user_instance)
            name = user_instance.first_name
        else:
            name = ''

        collection_name = f'chroma-databases/{project_id}'
        greetings = [
            'hi',
            'hello',
            'hey',
            'hui',
            'hiiii',
            'hii',
            'hiii',
            'heyyy',
            'hola',
            'good morning',
            'good night',
            'good evening',
            'good day',
            'good afternoon',
        ]
        not_uuid = str(project_id)
        chat_history_session = None
        datasource_instance = DataSource.objects.filter(project=project_instance, type=DataSource.Database).first()
        if datasource_instance:
            if query.lower().strip() in greetings:
                custom_message = generate_custom_prompt(query, name, str(not_uuid), True)
                qa_chains = retrieval_qa_chain(chat_history_session, project_id=str(not_uuid))
                model_id = user_experience_inst.qa_model_id
                if model_id in [12, 13]:
                    llm_chain = qa_chains.combine_docs_chain.llm_chain if is_memory else qa_chains.combine_documents_chain.llm_chain
                    chat_prompt = llm_chain.prompt
                    filtered_messages = [message for message in chat_prompt.messages if not isinstance(message, SystemMessagePromptTemplate)]
                    new_chat_prompt = ChatPromptTemplate(input_variables=chat_prompt.input_variables, messages=filtered_messages)
                    llm_chain.prompt = new_chat_prompt
                chat_response = greeting(qa_chains, custom_message, str(not_uuid))
            else:
                #  logic of database with updated response have to be put in here

                db_response = get_response_from_db(query, datasource_instance.id, conversation_id, str(not_uuid))
                try:
                    if isinstance(db_response, str):
                        db_response = ast.literal_eval(db_response)
                except Exception as e:
                    pass
                # Add new fields to the chat_response
                chat_response = {}
                chat_response['bot_message'] = db_response.get('bot_message', '')
                chat_response['is_graph'] = db_response.get('is_graph', False)  # Check if a graph was generated
                chat_response['sql_query'] = db_response.get('sql_query', '')
                chat_response['csv_url'] = db_response.get('csv_url', '')
                chat_response['is_csv'] = db_response.get('is_csv', False)

                # If the graph was generated, include image_url and graph_data
                if chat_response['is_graph']:
                    chat_response['image_url'] = db_response.get('image_url', '')
                    chat_response['graph_data'] = db_response.get('graph_data', {})
                else:
                    # If no graph, make sure those fields are not included
                    chat_response['image_url'] = None
                    chat_response['graph_data'] = None
        else:
            data_sources = DataSource.objects.select_related('project').filter(project=project_instance)
            doc_descriptions = "\n\n".join([f"Document {i + 1}: {doc.summary}" for i, doc in enumerate(data_sources)])
            try:

                response_state = initiate_graph().invoke(
                    {
                        "query": query,
                        "project_id": str(not_uuid),
                        "name": name,
                        "Description": doc_descriptions,
                        "conversation_id": "" if not conversation_id else conversation_id,
                        "bot_persona": project_setting_instance.custom_persona,
                        "retriever": get_retriever(str(project_id), project_setting_instance.combined_model_id),
                        "llm": get_llm(),
                    }
                )

                if response_state.get("error"):
                    return Response({'error': 'Error in answer generation', 'error-details': response_state.get("error")}, status=status.HTTP_400_BAD_REQUEST)
                chat_response = format_query_response(response_text=response_state.get("answer"), ranked_docs=response_state.get("docs"))
            except Exception as e:
                return Response({'error': 'Error in answer generation', 'error-details': str(e)}, status=status.HTTP_400_BAD_REQUEST)
            # chat_response = handle_query(query=new_query, name=name, project_id=str(not_uuid), chat_history_session=chat_history_session, conversation_id=conversation_id)
            # if query.lower().strip() in greetings:
            #     custom_message = generate_custom_prompt(query, name, str(not_uuid), True)
            #     qa_chains = retrieval_qa_chain(chat_history_session, project_id=str(not_uuid))
            #     model_id = user_experience_inst.qa_model_id
            #     if model_id in [12, 13]:
            #         llm_chain = qa_chains.combine_docs_chain.llm_chain if is_memory else qa_chains.combine_documents_chain.llm_chain
            #         chat_prompt = llm_chain.prompt
            #         filtered_messages = [message for message in chat_prompt.messages if not isinstance(message, SystemMessagePromptTemplate)]
            #         new_chat_prompt = ChatPromptTemplate(input_variables=chat_prompt.input_variables, messages=filtered_messages)
            #         llm_chain.prompt = new_chat_prompt
            #     chat_response = greeting(qa_chains, custom_message, str(not_uuid))
            # elif user_experience_inst.custom_persona is not None and user_experience_inst.custom_persona.strip() != '' and not user_experience_inst.custom_persona.isspace():
            #     custom_message = generate_custom_prompt(query, name, str(not_uuid))
            #     qa_chains = retrieval_qa_chain(chat_history_session, project_id=str(not_uuid))
            #     model_id = user_experience_inst.qa_model_id
            #     if model_id in [12, 13]:
            #         llm_chain = qa_chains.combine_docs_chain.llm_chain if is_memory else qa_chains.combine_documents_chain.llm_chain
            #         chat_prompt = llm_chain.prompt
            #         filtered_messages = [message for message in chat_prompt.messages if not isinstance(message, SystemMessagePromptTemplate)]
            #         new_chat_prompt = ChatPromptTemplate(input_variables=chat_prompt.input_variables, messages=filtered_messages)
            #         llm_chain.prompt = new_chat_prompt
            #     chat_response = chat_langchain(qa_chains, custom_message, str(not_uuid), new_query)
            # else:
            #     custom_message = generate_prompt(str(not_uuid))
            #     qa_chains = retrieval_qa_chain(chat_history_session, custom_message, str(not_uuid))
            #     chat_response = chat_langchain(qa_chains, query, str(not_uuid), new_query)
        # chat_response={'bot_message':'hello','citation':'citation'}
        if isinstance(chat_response, str):
            try:
                chat_response = chat_response.replace("'", '"').replace("False", "false").replace("None", "null")
                if not isinstance(chat_response, dict):
                    # print(type(chat_response))
                    # print(chat_response["bot_message"])
                    chat_response = json.loads(chat_response)
            except Exception as e:
                pass
        response_pattern = re.compile(
            r"(I'm sorry, but I could not find the answer in the provided documents(?: about .*?)?\.|"
            r"Based on the provided context, there is no specific information available to answer this question(?: about .*?)?\.|"
            r"There is insufficient data in the documents to provide a proper response(?: about .*?)?\."
            r"|I'm sorry, but .* your question\.|"
            r"I don't know (the answer to your question|the answer)\.|"
            r"I'm sorry, but I am an AI language model and I cannot assist with .*|"
            r"There is no information related to .*|"
            r"Sorry, I can't find the related information\.|"
            r"Based on the provided context, there is no specific mention of .*|"
            r"I don't have access to .*|"
            r"I'm sorry, but I couldn't find any information in the provided context about .*|"
            r"I don't have enough information to .*|"
            r"I don't have any information about .*|"
            r"I don't understand your question\. Can you please provide more information or clarify what you are asking\?|"
            r"I don't know\..*|"
            r"I don't know the answer to that question\.|"
            r"I'm sorry, but the provided context does not contain any information related to .*|"
            r"I don't know the answer to your question as it is not clear. Can you please provide more information or clarify your query\?|"
            r"I'm sorry, .*)",
            re.IGNORECASE,
        )
        data_source_id = chat_response.get('data_source_id', '')
        if data_source_id:
            data_instance = DataSource.objects.get(id=data_source_id)
            data_source_type = data_instance.type
            if data_instance.type == DataSource.Uploads:
                source = os.path.basename(chat_response['citation'])
                mime_type, _ = mimetypes.guess_type(source)
                profile_path = s3_instance.presigned_url(f'{project_id}/{source}', 'projects', 'inline', mime_type)
                chat_response['file_name'] = source
                chat_response['file_url'] = profile_path
            else:
                chat_response['file_name'] = chat_response['citation']
                chat_response['file_url'] = chat_response['citation']
        else:
            data_source_type = None
            chat_response['citation'] = None
            chat_response['data_source_id'] = None
        # if os.path.exists(path_file) and check.split('-:::-')[0] == project_id:
        #     chat_response['citation'] = 'Admin'
        # if 'There is no information related to' in chat_response['bot_message'] or "I don't know." in chat_response['bot_message'] or 'The context provided does not' in chat_response['bot_message']:
        #     chat_response['citation'] = ''
        ans = chat_response['bot_message']
        if response_pattern.search(ans):
            chat_response["citation"] = ""
            chat_response["file_name"] = ""
            chat_response["file_url"] = ""
            chat_response["score"] = None

        unique_id = datetime.now().strftime('%H%M%S')
        bill_instance.no_of_queries = int(bill_instance.no_of_queries) + 1
        noContent = len(ans.split()) + len(query.split())
        bill_instance.no_of_content = int(bill_instance.no_of_content) + noContent
        bill_instance.no_of_queries = int(bill_instance.no_of_queries) + 1
        if bill_instance.plan_expiry_at < datetime.now(timezone.utc):
            bill_instance.is_plan_expired = True
        bill_instance.save()
        plan = bill_instance.subscription
        # plan_instance = PlansAndFeature.objects.get(id=plan.id)
        max_content = plan.allowed_no_of_content
        max_queries = plan.allowed_no_of_queries

        if int(max_content) < int(bill_instance.no_of_content) or int(max_queries) < int(bill_instance.no_of_queries):
            return Response(
                {
                    'message': 'Content limit exceeded',
                    'unique_id': '',
                    'status': '403',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        bill_instance.save()
        if bill_instance.plan_expiry_at < datetime.now(timezone.utc):

            bill_instance.is_plan_expired = True
            bill_instance.save()
        plan = bill_instance.subscription

        if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and plan.plan_name.name == 'free':

            return Response(
                {
                    'message': MESSAGES['plan-expired'],
                    'unique_id': '',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        elif bill_instance.is_plan_expired:
            return Response(
                {
                    'message': MESSAGES['plan-expired'],
                    'unique_id': '',
                    'status': '403',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        project_setting_instance = ProjectSetting.objects.get(project=project_instance)
        project_setting_instance.content_count += noContent
        project_setting_instance.save()

        user_agent_string = request.META.get('HTTP_USER_AGENT', '')

        try:
            conversation_name = query

            if conversation_id is None:
                # Check if the user has reached the maximum number of conversations allowed in the subscription plan
                if plan.allowed_no_of_conversations <= bill_instance.no_of_conversations:
                    return Response(
                        {"message": "You have reached the maximum number of conversations allowed in the subscription plan."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            if conversation_id and ChatConversation.objects.filter(id=conversation_id, status=ChatConversation.Status.SESSION_OUT).exists():
                conversation_id = None
            conversation, created = ChatConversation.objects.get_or_create(
                id=conversation_id,
                defaults={'user': user_instance, 'project': project_instance, 'conversation_name': query, 'name_show': "Anonymous", 'channel': (ChatConversation.Channel.MOBILE if user_agent_string == project_setting_instance.embed_app_name else ChatConversation.Channel.CHAT_BOX)},
            )

            # Save the new chat message
            bot_dict_message = {
                'bot_message': chat_response.get('bot_message', ''),
                'citation': chat_response.get('citation', ''),
                'data_source_id': chat_response.get('data_source_id', ''),
                'is_graph': chat_response.get('is_graph', False),
                'sql_query': chat_response.get('sql_query', ''),
                'csv_url': chat_response.get('csv_url', ''),
                'is_csv': chat_response.get('is_csv', False),
                'image_url': chat_response.get('image_url', ''),
                'graph_data': chat_response.get('graph_data', {}),
                'page': chat_response.get('page', []),
                'row': chat_response.get('row', []),
                'page_name': chat_response.get('page_name', []),
            }
            chat_message = ChatMessage.objects.create(
                conversation=conversation,
                user_message=query,
                bot_message=bot_dict_message,
                user=user_instance,
            )
            chat_response['chat_message_id'] = chat_message.id
            if created and is_collecting_leads and project_lead_instance:
                conversation.project_lead = project_lead_instance
                conversation.name_show = project_lead_instance.lead.name
            conversation.updated_at = chat_message.created_at
            conversation.status = ChatConversation.Status.LIVE
            conversation.save()
        except Exception as e:
            return Response(
                {"message": f"Failed to save conversation: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        if data_source_type in [DataSource.AWS_S3, DataSource.OneDrive, DataSource.GoogleDrive]:
            chat_response.pop('citation', None)
        return Response(
            {
                'bot_message': chat_response,
                # 'citation': citation_value,
                'conversation_id': conversation.id,
                'unique_id': unique_id,
            }
        )


class EmbedLeads(APIView):

    @get_embed_leads_schema
    def get(self, request, project_id):
        try:
            project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
            if project_setting_instance and not project_setting_instance.is_collecting_leads:
                return Response(
                    {'error': 'Lead collection is disabled for this project.'},
                    status=status.HTTP_403_FORBIDDEN,
                )

            lead_type = request.query_params.get('lead_type', '')
            search_filter = request.query_params.get('search_filter', '')
            if lead_type and lead_type not in [LeadUser.HOT, LeadUser.WARM, LeadUser.COLD]:
                return Response({'error': 'Invalid lead type.'}, status=status.HTTP_400_BAD_REQUEST)
            project_lead_instance = ProjectLead.objects.filter(project_id=project_id).order_by('-created_at')
            if search_filter:
                project_lead_instance = project_lead_instance.filter(Q(lead__name__icontains=search_filter) | Q(lead__email__icontains=search_filter))
            if lead_type:
                project_lead_instance = project_lead_instance.filter(lead__type=lead_type)
            # lead_analyzer = LeadAnalyzer()
            response_list = []
            EmbedLeads.update_lead_score(project_id)
            for project_lead in project_lead_instance:

                response_list.append(
                    {
                        'agent_lead_id': project_lead.id,
                        'name': project_lead.lead.name,
                        'phone_number': project_lead.lead.phone_number,
                        'email': project_lead.lead.email,
                        # 'chat_conversation_ids': ChatConversation.objects.filter(project_lead=project_lead).order_by('-created_at').values_list('id', flat=True),  # TEST:
                        'total_score': project_lead.lead.score,
                        'lead_type': project_lead.lead.type,
                    }
                )

            return Response(response_list, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {"error": f"{str(e)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def update_lead_score(project_id):
        try:
            project_lead_instances = ProjectLead.objects.filter(project_id=project_id)
            lead_analyzer = LeadAnalyzer()

            for project_lead in project_lead_instances:
                lead = project_lead.lead

                # Retrieve all non-LIVE conversations ordered descending by creation date
                conversations = ChatConversation.objects.filter(project_lead=project_lead).exclude(status=ChatConversation.Status.LIVE).order_by('-updated_at')
                if not conversations.exists():
                    continue

                # Initialize detailed score from the lead
                cur_detailed_score = lead.detailed_score
                latest_updated_at = lead.last_chat_query_date
                score_updated = False

                # Process each conversation individually if it's newer than the last processed date
                for conversation in conversations:
                    # Only process conversations updated after last_chat_query_date
                    if lead.last_chat_query_date and conversation.updated_at <= lead.last_chat_query_date:
                        continue

                    # Call the analyzer with just this conversation and current detailed score
                    score_info, last_messages_created_at = lead_analyzer.analyze_chat_conversation_list([str(conversation.id)], previous_detailed_score=cur_detailed_score)

                    # Update the detailed score cumulatively
                    cur_detailed_score = score_info

                    # Track the latest conversation date we've processed
                    if latest_updated_at is None or conversation.updated_at > latest_updated_at:
                        latest_updated_at = conversation.updated_at

                    score_updated = True

                # Only update the lead if we processed any new conversations
                if score_updated:
                    # Update the lead with the latest score information
                    lead.score = cur_detailed_score.get('lead_score', {}).get('total_score', 0.0)
                    lead.type = cur_detailed_score.get('lead_score', {}).get('quality', 'cold')
                    lead.detailed_score = cur_detailed_score
                    lead.last_chat_query_date = latest_updated_at

                    # Save only the fields that were updated
                    lead.save(update_fields=['score', 'type', 'detailed_score', 'last_chat_query_date'])

        except Exception as e:
            traceback.print_exc()
            raise Exception(f'Error (update_lead_score): {str(e)}')

    @post_embed_leads_schema
    def post(self, request, project_id):
        try:
            serializer = LeadFormSerializer(data=request.data)

            if not serializer.is_valid():
                return Response(
                    {
                        'message': 'Please enter valid email and phone number',
                        'error-details': serializer.errors,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            email = serializer.validated_data['email'].lower()
            phone_number = serializer.validated_data['phone_number']
            name = serializer.validated_data['name']

            # Get the current project and its organization
            project = Project.objects.get(id=project_id)

            # Check for existing lead in the SAME organization
            existing_project_lead = ProjectLead.objects.filter(project_id=project_id, lead__email=email, lead__phone_number=phone_number).first()

            if existing_project_lead:
                # Use existing lead for this organization
                lead_user_instance = existing_project_lead.lead
                if lead_user_instance.name != name:
                    lead_user_instance.name = name
                    lead_user_instance.save(update_fields=['name'])
            else:
                # Create new lead since it doesn't exist in this organization
                lead_user_instance = LeadUser.objects.create(email=email, phone_number=phone_number, name=name, score=0.0, type='Cold')

            # Create ProjectLead if it doesn't exist for this specific project
            project_lead, created = ProjectLead.objects.get_or_create(lead=lead_user_instance, project_id=project_id)

            return Response(
                {
                    'message': 'Thanks for submitting your information. now you can continue with chatbot.',
                    'lead_id': lead_user_instance.id,
                },
                status=status.HTTP_201_CREATED,
            )

        except Project.DoesNotExist:
            return Response({'error': 'Project not found.'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            print(f"Error creating lead: {str(e)}")
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class LeadAnalyzer:
    def __init__(self, max_workers: int = 3):
        """Initialize with LLM and configure parallel processing"""

        self.MAX_WORKERS = max_workers
        self.llm = AzureChatOpenAI(
            api_key=settings.AZURE_API_KEY,
            model='gpt-4o-mini',
            azure_endpoint=settings.AZURE_ENDPOINT,
            openai_api_version="2024-08-01-preview",
        )
        # self.llm = ChatOpenAI(
        #     model_name='gpt-4o-mini',
        #     api_key=settings.OPENAI_API_KEY,
        #     temperature=1,
        # )

        # Configure scoring weights
        self.weights = {'engagement': 0.25, 'intent': 0.5, 'sentiment': 0.25, 'contact': 0.0}
        self.engagement_weights = {'duration': 0.5, 'message_count': 0.5}
        self.intent_weights = {
            'pricing_inquiry': 7,
            'demo_request': 9,
            'sales_contact': 10,
            'product_question': 6,
            'technical_support': 5,
            'general_inquiry': 3,
        }
        self.contact_weights = {'email': 0.5, 'phone': 0.3, 'company': 0.2}

        # Intent thresholds
        self.INTENT_CONFIDENCE_THRESHOLD = 0.7
        self.KEY_TOPICS_THRESHOLD = 3
        self.categories = {
            "Hot": (7, float("inf")),
            "Warm": (5, 7),
            "Cold": (0, 5),
        }
        self.CHAT_TIME_OUT = 3 * 60
        self._set_prompt()

    def _set_prompt(self):
        valid_intents_type = str(', '.join(self.intent_weights.keys()))
        self.prompt = f"""You are a lead analysis expert. Analyze this conversation and provide a detailed JSON response.
                Rules for analysis:
                1. For intents:
                - Identify ALL applicable intents, not just the primary one
                - Each intent must have a confidence score (0.0-1.0) based on how clearly it's expressed
                - Valid types: {valid_intents_type}

                2. For sentiment:
                - Score must be between -1.0 (very negative) and 1.0 (very positive)
                - Consider the overall tone, not just individual words
                - Label must be: positive, negative, or neutral
                - Neutral should be used when mixed or unclear

                3. For key_topics:
                - Include specific products, features, or services mentioned
                - Include business needs or pain points discussed
                - Include any timeline or urgency indicators
                - List at least {self.KEY_TOPICS_THRESHOLD} topics if possible

                Provide your analysis in this exact JSON structure:
                {{
                    "intents": [
                        {{"type": "string", "confidence": float}}
                    ],
                    "sentiment": {{
                        "score": float,
                        "label": "string"
                    }},
                    "contact_info": {{
                        "email": "string",
                        "phone": "string",
                        "company": "string"
                    }},
                    "key_topics": ["string"]
                }}

                Conversation to analyze:
                """
        # {text}

        # Respond ONLY with the JSON object, no other text."""

    @lru_cache(maxsize=1000)
    def _llm_chat_analyzer(self, text: str) -> Dict:
        """Analyze text using model"""
        try:
            prompt = f"{self.prompt}\n" f"{text}\n" "Respond ONLY with the JSON object, no other text."

            response = self.llm.invoke(prompt).content

            # Check if response is empty or whitespace
            if not response or response.isspace():
                print(f"Warning: Empty response from LLM for text: {text[:100]}...")
                return self._get_default_analysis()  # Create a default analysis method

            # Try to fix common JSON format issues
            # Sometimes LLMs add markdown code block markers
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]

            return json.loads(response.strip())

        except json.JSONDecodeError as je:
            print(f"JSON decode error: {je}")
            print(f"Raw response: {response[:200]}...")  # Print beginning of response
            return self._get_default_analysis()

        except Exception as e:
            print(f"Error analyzing text:\n {traceback.format_exc()}\n {e} ")
            return self._get_default_analysis()

    def _get_default_analysis(self) -> Dict:
        """Return default analysis when LLM processing fails"""
        return {"intents": [{"type": "general_inquiry", "confidence": 0.5}], "sentiment": {"score": 0.0, "label": "neutral"}, "contact_info": {"email": "", "phone": "", "company": ""}, "key_topics": ["general inquiry"]}

    def analyze_chat_conversation_list(self, chat_conversation_ids, previous_detailed_score) -> Dict:
        """Analyze multiple chat sessions efficiently"""
        try:
            chat_sessions = []
            last_messages_created_at = []

            for chat_conversation_id in chat_conversation_ids:
                # Query messages ordered by creation time
                messages = ChatMessage.objects.filter(conversation_id=chat_conversation_id).order_by('created_at')

                last_messages_created_at.append(messages.last().created_at if messages else None)
                message_queries = []
                # message_queries = []
                duration = 0
                prev_time = None

                for message in messages:

                    message_queries.append(message.user_message)

                    if prev_time is not None:
                        cur_duration = (message.created_at - prev_time).total_seconds()
                        if cur_duration < self.CHAT_TIME_OUT:
                            duration += cur_duration

                    prev_time = message.created_at

                chat_sessions.append(
                    {
                        "message_queries": message_queries,
                        "duration": duration,
                        "message_count": messages.count(),
                    }
                )

            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as executor:
                session_analyses = list(executor.map(self._analyze_session_chats, chat_sessions))

            # # Aggregate results
            new_score = self._aggregate_analyses(chat_sessions, session_analyses)
            return (
                self._update_last_score(previous_detailed_score, new_score),
                last_messages_created_at,
            )

        except Exception as e:
            print(f"Error in session analysis: {str(e)}")
            raise Exception(f'Error is lead analyzer: {str(e)}')
            # return self._get_default_lead_score()

    def _update_last_score(self, previous_score, new_score):
        try:
            # Initialize previous_score if None
            if previous_score is None:
                previous_score = self._get_default_lead_score()

            # Get components with proper default values
            prev_components = previous_score.get('lead_score', {}).get('components', {})
            new_components = new_score.get('lead_score', {}).get('components', {})

            # Calculate updated component scores
            engagement = min(prev_components.get('engagement', 0) + new_components.get('engagement', 0), 10)
            intent = max(prev_components.get('intent', 0), new_components.get('intent', 0))
            sentiment = max(prev_components.get('sentiment', 0), new_components.get('sentiment', 0))

            # Calculate new total score using the weights
            total_score = engagement * self.weights['engagement'] + intent * self.weights['intent'] + sentiment * self.weights['sentiment']

            # Ensure total score is not zero if components have values
            if engagement > 0 or intent > 0 or sentiment > 0:
                total_score = max(total_score, new_score['lead_score']['total_score'])

            # Update session metrics
            prev_sessions = previous_score.get('session_metrics', {})
            new_sessions = new_score.get('session_metrics', {})

            updated_score = {
                "lead_score": {"total_score": round(total_score, 2), "quality": self._get_lead_quality(total_score), "components": {"engagement": round(engagement, 2), "intent": round(intent, 2), "sentiment": round(sentiment, 2), "contact": round(prev_components.get('contact', 0), 2)}},
                "session_metrics": {
                    "total_sessions": prev_sessions.get('total_sessions', 0) + new_sessions.get('total_sessions', 0),
                    "total_duration": prev_sessions.get('total_duration', 0) + new_sessions.get('total_duration', 0),
                    "total_messages": prev_sessions.get('total_messages', 0) + new_sessions.get('total_messages', 0),
                    "avg_duration": max(prev_sessions.get('avg_duration', 0), new_sessions.get('avg_duration', 0)),
                    "avg_messages": max(prev_sessions.get('avg_messages', 0), new_sessions.get('avg_messages', 0)),
                },
                "intents": list(set(previous_score.get('intents', []) + new_score.get('intents', []))),
                "contact_info": {**previous_score.get('contact_info', {}), **new_score.get('contact_info', {})},
                "session_details": (previous_score.get('session_details', []) + new_score.get('session_details', [])),
            }

            print(f"Updated score calculation: {total_score} from components: {engagement}, {intent}, {sentiment}")
            return updated_score

        except Exception as e:
            traceback.print_exc()
            raise Exception(f'Error in updating lead score: {str(e)}')

    def _clean_text(self, messages: List[str]) -> str:
        """Clean and prepare chat messages for analysis"""
        # Combine messages with clear separation
        combined = "\n".join(messages)

        # Basic text cleaning
        cleaned = re.sub(r'\s+', ' ', combined)  # Remove extra whitespace
        cleaned = re.sub(r'\b(\w+)(?:\s+\1\b)+', r'\1', cleaned)  # Remove immediate duplicates

        return cleaned.strip()

    def _analyze_session_chats(self, session_chats):
        """Analyze a single chat session"""
        try:
            # Combine messages with context
            clean_text = self._clean_text(session_chats.get('message_queries', []))
            if not clean_text:
                return self._get_default_analysis()

            analysis = self._llm_chat_analyzer(clean_text)
            return analysis

        except Exception as e:
            print(f"Error analyzing session: {traceback.format_exc()}")
            return self._get_default_analysis()

    def _aggregate_analyses(self, chat_sessions, analyses) -> Dict:
        """Aggregate analyses from multiple sessions"""
        total_duration = sum((session['duration'] for session in chat_sessions), 0)
        total_messages = sum(session['message_count'] for session in chat_sessions)

        # Filter out None values
        valid_analyses = [a for a in analyses if a is not None]

        if not valid_analyses:
            return self._get_default_lead_score()

        # Collect all intents and contact info
        all_intents = []
        contact_info = {}
        total_sentiment = 0

        for analysis in valid_analyses:
            if "intents" in analysis:
                all_intents.extend([intent["type"] for intent in analysis["intents"] if "confidence" in intent and intent["confidence"] >= self.INTENT_CONFIDENCE_THRESHOLD])

            # Update contact info
            if "contact_info" in analysis:
                for key, value in analysis["contact_info"].items():
                    if value:
                        contact_info.setdefault(key, []).append(value)

            # Aggregate sentiment
            if "sentiment" in analysis and "score" in analysis["sentiment"]:
                total_sentiment += analysis["sentiment"]["score"]

        # Calculate scores
        engagement_score = sum(map(self._calculate_engagement_score, chat_sessions)) / max(len(chat_sessions), 1)
        intent_score = self._calculate_intent_score(all_intents)
        sentiment_score = (total_sentiment / max(len(valid_analyses), 1) + 1) * 5
        contact_score = self._calculate_contact_score(contact_info)

        # Calculate final score
        final_score = engagement_score * self.weights['engagement'] + intent_score * self.weights['intent'] + sentiment_score * self.weights['sentiment'] + contact_score * self.weights['contact']

        return {
            "lead_score": {
                "total_score": round(final_score, 2),
                "quality": self._get_lead_quality(final_score),
                "components": {
                    "engagement": round(engagement_score, 2),
                    "intent": round(intent_score, 2),
                    "sentiment": round(sentiment_score, 2),
                    "contact": round(contact_score, 2),
                },
            },
            "session_metrics": {
                "total_sessions": len(chat_sessions),
                "total_duration": total_duration,
                "total_messages": total_messages,
                "avg_duration": round(total_duration / len(chat_sessions), 2),
                "avg_messages": round(total_messages / len(chat_sessions), 2),
            },
            "intents": list(set(all_intents)),
            "contact_info": contact_info,
            "session_details": analyses,
        }

    def _calculate_contact_score(self, contact_info) -> float:
        """Calculate score based on contact info"""
        contact_score = 0
        contact_score = sum(self.contact_weights.get(key, 0) for key in contact_info if len(contact_info[key]) > 0)
        return min(10, 10 * contact_score)

    def _calculate_engagement_score(self, session) -> float:
        """Calculate engagement score based on duration and message count"""
        # Score factors
        duration_score = min(session['duration'] / 300, 1)  # Cap at 5 minutes
        message_count_score = min(len(session['message_queries']) / 5, 1)  # Cap at 5 messages
        return (duration_score * self.engagement_weights['duration'] + message_count_score * self.engagement_weights['message_count']) * 10

    def _calculate_intent_score(self, intents) -> float:
        """Calculate score based on detected intents"""
        if not intents:
            return 0.0
        return min(10.0, sum(self.intent_weights.get(intent, 3) for intent in set(intents)) / len(intents))

    def _get_lead_quality(self, score: float) -> str:
        """Convert numerical score to quality rating"""
        for category, (lower, upper) in self.categories.items():
            if score >= lower and score < upper:
                return category

    def _get_default_lead_score(self) -> Dict:
        """Default response when analysis fails"""
        return {
            "lead_score": {
                "total_score": 5.0,
                "quality": "Lukewarm",
                "components": {"engagement": 5.0, "intent": 5.0, "sentiment": 5.0, "contact": 5.0},
            },
            "session_metrics": {
                "total_sessions": 0,
                "total_duration": 0,
                "total_messages": 0,
                "avg_duration": 0,
                "avg_messages": 0,
            },
            "intents": ["general_inquiry"],
            "contact_info": {"email": False, "phone": False, "company": False},
            "session_details": [],
        }
