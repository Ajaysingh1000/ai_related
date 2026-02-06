from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from super_admin.custom_permissions.super_admin_permissions import IsSuperAdminGroup
from projects.models import Project, ProjectSetting, EventLog, DataSource, DataChunkProcess, Tag
from super_admin.serializers import SuperAdminAgentSerializer, GrantSuperAgentAccessSerializer, UpdateProjectSettingSerializer
from progpt_backend.utils import log_event
from progpt_backend.llm.celery import trigger_lambda, LambdaEvent
from projects.const import MAX_FILE_SIZE
from progpt_backend.aws import S3
from projects.utils.s3_data_loader import extract_and_load_from_s3
from projects.apis.google_drive import extract_and_load_from_gdrive
from projects.utils.file_validation import send_crawl_status_to_channel_layer
import json
import base64
import logging
import random
from accounts.models import Organization, PlansAndFeature
from django.utils import timezone
from django.db.models import Count, Prefetch
from django.db import transaction
from super_admin.utils import apply_filters_and_pagination

logger = logging.getLogger(__name__)


class SuperAdminAgentListAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, agent_id=None):
        """List all agents or get single agent with full details"""
        # try:
        #     super_admin_org = Organization.objects.get(owner=-1)

        #     if agent_id:
        #         agent = (
        #             Project.objects.select_related('user', 'projectsetting')
        #             .prefetch_related('allowed_organizations', 'allowed_plans', 'tags', Prefetch('datasource_set', queryset=DataSource.objects.filter(is_deleted=False)))
        #             .get(id=agent_id, organization=super_admin_org, is_sa_agent=True, is_active=True)
        #         )

        #         setting = getattr(agent, 'projectsetting', None)
        #         datasources_info = [{'id': ds.id, 'name': ds.name, 'type': ds.type, 'data_url': ds.data_url, 'crawled_status': ds.crawled_status} for ds in agent.datasource_set.all()]

        #         agent_data = {
        #             'id': agent.id,
        #             'name': agent.name,
        #             'created_by': agent.user.username if agent.user else None,
        #             'created_at': agent.created_at,
        #             'is_active': agent.is_active,
        #             'marketplace_public': agent.marketplace_public,
        #             'allowed_organizations': list(agent.allowed_organizations.values('id', 'name')),
        #             'allowed_plans': list(agent.allowed_plans.values('id', 'name')),
        #             'tags': [tag.name for tag in agent.tags.all()],
        #             'datasources': datasources_info,
        #             'custom_persona': setting.custom_persona if setting else None,
        #             'custom_persona_type': setting.custom_persona_type if setting else None,
        #         }
        #         return Response(agent_data, status=status.HTTP_200_OK)

        #     queryset = (
        #         Project.objects.filter(organization=super_admin_org, is_sa_agent=True, is_active=True).select_related('user', 'projectsetting').prefetch_related(Prefetch('datasource_set', queryset=DataSource.objects.filter(is_deleted=False))).annotate(assigned_users_count=Count('superagentmap'))
        #     )

        #     page, paginator = apply_filters_and_pagination(queryset, request, search_fields=['name', 'user__username'], filter_fields={'is_active': 'is_active'}, ordering_fields=['created_at', 'name'], default_ordering='-created_at')

        #     agents_data = []
        #     for agent in page:
        #         setting = getattr(agent, 'projectsetting', None)
        #         datasources_info = [{'id': ds.id, 'name': ds.name, 'type': ds.type} for ds in agent.datasource_set.all()]

        #         agents_data.append(
        #             {
        #                 'id': agent.id,
        #                 'name': agent.name,
        #                 'created_by': agent.user.username if agent.user else None,
        #                 'created_at': agent.created_at,
        #                 'is_active': agent.is_active,
        #                 'custom_persona': setting.custom_persona if setting else None,
        #                 'custom_persona_type': setting.custom_persona_type if setting else None,
        #                 'datasources': datasources_info,
        #                 'assigned_users_count': agent.assigned_users_count,
        #             }
        #         )

        #     return paginator.get_paginated_response(agents_data)
        # except Project.DoesNotExist:
        #     return Response({'error': 'Super agent not found'}, status=status.HTTP_404_NOT_FOUND)
        # except Organization.DoesNotExist:
        #     return Response({'error': 'Super admin organization not found'}, status=status.HTTP_404_NOT_FOUND)
        # except Exception as e:
        #     logger.error(f"Error fetching super admin agents: {e}", exc_info=True)
        #     return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({'meesage': 'Dummy api'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SuperAdminAgentAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, agent_id=None):
        """List all agents or get single agent with full details"""
        try:
            super_admin_org = Organization.objects.get(owner=-1)

            if agent_id:
                agent = Project.objects.select_related('user', 'projectsetting').prefetch_related('allowed_organizations', 'allowed_plans', 'tags', Prefetch('datasource_set', queryset=DataSource.objects.filter(is_deleted=False))).get(id=agent_id, organization=super_admin_org, is_sa_agent=True)

                setting = getattr(agent, 'projectsetting', None)
                datasources_info = [{'id': ds.id, 'name': ds.name, 'type': ds.type, 'data_url': ds.data_url, 'crawled_status': ds.crawled_status} for ds in agent.datasource_set.all()]

                agent_data = {
                    'id': agent.id,
                    'name': agent.name,
                    'created_by': agent.user.username if agent.user else None,
                    'created_at': agent.created_at,
                    'is_active': agent.is_active,
                    'marketplace_public': agent.marketplace_public,
                    'allowed_organizations': list(agent.allowed_organizations.values('id', 'name')),
                    'allowed_plans': list(agent.allowed_plans.values('id', 'name')),
                    'tags': [tag.name for tag in agent.tags.all()],
                    'datasources': datasources_info,
                    'custom_persona': setting.custom_persona if setting else None,
                    'custom_persona_type': setting.custom_persona_type if setting else None,
                }
                return Response(agent_data, status=status.HTTP_200_OK)

            queryset = (
                Project.objects.filter(organization=super_admin_org, is_sa_agent=True, is_active=True).select_related('user', 'projectsetting').prefetch_related(Prefetch('datasource_set', queryset=DataSource.objects.filter(is_deleted=False))).annotate(assigned_users_count=Count('superagentmap'))
            )

            page, paginator = apply_filters_and_pagination(queryset, request, search_fields=['name', 'user__username'], filter_fields={'is_active': 'is_active'}, ordering_fields=['created_at', 'name'], default_ordering='-created_at')

            agents_data = []
            for agent in page:
                setting = getattr(agent, 'projectsetting', None)
                datasources_info = [{'id': ds.id, 'name': ds.name, 'type': ds.type} for ds in agent.datasource_set.all()]

                agents_data.append(
                    {
                        'id': agent.id,
                        'name': agent.name,
                        'created_by': agent.user.username if agent.user else None,
                        'created_at': agent.created_at,
                        'is_active': agent.is_active,
                        'custom_persona': setting.custom_persona if setting else None,
                        'custom_persona_type': setting.custom_persona_type if setting else None,
                        'datasources': datasources_info,
                        'assigned_users_count': agent.assigned_users_count,
                    }
                )

            return paginator.get_paginated_response(agents_data)
        except Project.DoesNotExist:
            return Response({'error': 'Super agent not found'}, status=status.HTTP_404_NOT_FOUND)
        except Organization.DoesNotExist:
            return Response({'error': 'Super admin organization not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error fetching super admin agents: {e}", exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @transaction.atomic
    def patch(self, request, agent_id):
        """Edit an existing super admin agent"""
        try:
            super_admin_org = Organization.objects.get(owner=-1)
            agent = Project.objects.get(id=agent_id, organization=super_admin_org, is_sa_agent=True)

            # Update basic fields
            if 'name' in request.data:
                agent.name = request.data['name']
                agent.save(update_fields=['name'])

            # Update is_active field
            if 'is_active' in request.data:
                is_active = request.data['is_active']
                if isinstance(is_active, str):
                    is_active = is_active.lower() == 'true'
                else:
                    is_active = bool(is_active)
                agent.is_active = is_active
                agent.save(update_fields=['is_active'])

            # Update tags
            if 'tags' in request.data:
                self._handle_tags(agent, request.data['tags'])

            # Update project settings
            setting = getattr(agent, 'projectsetting', None)
            if setting:
                if 'custom_persona' in request.data:
                    setting.custom_persona = request.data['custom_persona']
                if 'custom_persona_type' in request.data:
                    setting.custom_persona_type = request.data['custom_persona_type']
                setting.save()

            # Update knowledge base (data sources)
            if any(key in request.data for key in ['url_keys', 'sitemap_key', 'space_keys_json', 'aws_keys', 'googleDriveFiles', 'one_drive_keys', 'hidden_files']):
                self._process_data_sources(agent, request)

            # Update agent access
            self._assign_agent_access(agent, request.data)

            EventLog.objects.create(project=agent, event_type='updated', message=f'Super Agent {agent.name} was updated', user=request.user, created_at=timezone.now())

            return Response({'message': 'Agent updated successfully'}, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Agent not found'}, status=status.HTTP_404_NOT_FOUND)
        except Organization.DoesNotExist:
            return Response({'error': 'Super admin organization not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error updating super agent: {e}", exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @transaction.atomic
    def post(self, request):
        try:
            serializer = SuperAdminAgentSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            project_instance = self._create_super_admin_project(request, serializer.validated_data)
            return Response({'message': 'Super agent created successfully', 'agent_id': project_instance.id, 'agent_name': project_instance.name}, status=status.HTTP_201_CREATED)
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error creating super agent: {e}", exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @transaction.atomic
    def delete(self, request, agent_id):
        """Soft delete a super admin agent by setting is_active to False"""
        try:
            if not agent_id:
                return Response({'error': 'Agent ID is required for deletion'}, status=status.HTTP_400_BAD_REQUEST)

            super_admin_org = Organization.objects.get(owner=-1)
            agent = Project.objects.get(id=agent_id, organization=super_admin_org, is_sa_agent=True, is_active=True)

            agent.is_active = False
            agent.save(update_fields=['is_active'])

            EventLog.objects.create(project=agent, event_type='deleted', message=f'Super Agent {agent.name} was deleted', user=request.user, created_at=timezone.now())

            return Response({'message': 'Agent deleted successfully'}, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Agent not found'}, status=status.HTTP_404_NOT_FOUND)
        except Organization.DoesNotExist:
            return Response({'error': 'Super admin organization not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error deleting super agent: {e}", exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _create_super_admin_project(self, request, validated_data):
        """Create project without billing checks for super admin/marketplace"""

        project_name = validated_data.get('name')
        tag_names = validated_data.get('tags', [])

        super_admin_org = Organization.objects.get(owner=-1)

        if Project.objects.filter(name=project_name, organization=super_admin_org).exists():
            return Response({'error': 'Agent with this name already exists'}, status=status.HTTP_409_CONFLICT)

        project_instance = Project.objects.create(name=project_name, chroma_db_path=' ', organization=super_admin_org, user=request.user, is_sa_agent=True, created_at=timezone.now(), rating=round(random.uniform(1.5, 5.0), 1))

        # Handle tags
        if tag_names:
            self._handle_tags(project_instance, tag_names)

        ProjectSetting.objects.create(project=project_instance, custom_persona=validated_data.get('custom_persona'), custom_persona_type=validated_data.get('custom_persona_type', ProjectSetting.PersonaCategory.CUSTOM))

        EventLog.objects.create(project=project_instance, event_type='created', message=f'Super Agent {project_instance.name} was created', user=request.user, created_at=timezone.now())

        self._process_data_sources(project_instance, request)
        self._assign_agent_access(project_instance, request.data)
        return project_instance

    def _handle_tags(self, project, tag_names):
        """Parse and assign tags to project"""
        if isinstance(tag_names, str):
            tag_names = json.loads(tag_names)

        tags = []
        for tag_name in tag_names:
            if isinstance(tag_name, str) and tag_name.startswith('['):
                tag_name = json.loads(tag_name)
            if isinstance(tag_name, list):
                tags.extend([Tag.objects.get_or_create(name=t.strip().lower())[0] for t in tag_name])
            else:
                tags.append(Tag.objects.get_or_create(name=tag_name.strip().lower())[0])
        project.tags.set(tags)

    def _assign_agent_access(self, agent, data):
        """Assign agent to organizations or plans"""
        org_ids = data.get('org_ids', [])
        plan_ids = data.get('plan_ids', [])
        is_marketplace_visible = data.get('is_marketplace_visible')

        if isinstance(org_ids, str):
            org_ids = json.loads(org_ids)
        if isinstance(plan_ids, str):
            plan_ids = json.loads(plan_ids)

        if is_marketplace_visible is not None:
            if isinstance(is_marketplace_visible, str):
                is_marketplace_visible = is_marketplace_visible.lower() == 'true'
            else:
                is_marketplace_visible = bool(is_marketplace_visible)

        if org_ids is not None:
            valid_orgs = Organization.objects.filter(id__in=org_ids) if org_ids else []
            agent.allowed_organizations.set(valid_orgs)

        if plan_ids is not None:
            valid_plans = PlansAndFeature.objects.filter(id__in=plan_ids) if plan_ids else []
            agent.allowed_plans.set(valid_plans)

        if is_marketplace_visible is not None:
            agent.marketplace_public = is_marketplace_visible
            agent.save(update_fields=['marketplace_public'])

    def _process_data_sources(self, project_instance, request):
        """Process all data sources for super admin project"""
        try:
            data = request.data
            url_keys = json.loads(data.get('url_keys', '[]'))
            sitemap_key = json.loads(data.get('sitemap_key', '[]'))
            space_keys_json = json.loads(data.get('space_keys_json', '[]'))
            aws_keys = json.loads(data.get('aws_keys', '[]'))
            google_drive_keys = json.loads(data.get('googleDriveFiles', '[]'))

            self._process_urls(project_instance, url_keys, request.user)
            self._process_sitemaps(project_instance, sitemap_key, request.user)
            self._process_confluence(project_instance, space_keys_json, data, request.user)
            self._process_files(project_instance, request)
            self._process_aws_s3(project_instance, aws_keys, request.user)
            self._process_google_drive(project_instance, google_drive_keys, request.user)
        except Exception as e:
            print(f"\n\n Error processing data sources: {e} \n\n")

    def _process_urls(self, project_instance, url_keys, user):
        """Process URL data sources"""
        for item in url_keys:
            url_instance = DataSource.objects.create(
                project=project_instance, data_url=item.get('url', ''), name=item.get('url', ''), type=DataSource.WebURL, crawled_status=DataSource.PENDING, is_fetch_attachments_enabled=item.get('key', False), auto_crawl_time=item.get('url_crawl', 'never'), user=user
            )
            log_event(project=project_instance, event_type=EventLog.ADDED, user=user, message=f"URL {item.get('url', '')} has been added")
            send_crawl_status_to_channel_layer(project_id=project_instance.pk, ds_id=url_instance.pk)
            trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=url_instance.pk, billing_instance_id=None)

    def _process_sitemaps(self, project_instance, sitemap_key, user):
        """Process sitemap data sources"""
        for item in sitemap_key:
            sitemap_instance = DataSource.objects.create(project=project_instance, data_url=item.get('sitemap'), name=item.get('sitemap'), type=DataSource.SiteMap, crawled_status=DataSource.PENDING, auto_crawl_time=item.get('url_crawl', 'never'), user=user)
            log_event(project=project_instance, event_type=EventLog.ADDED, user=user, message=f"Sitemap {item.get('sitemap', '')} has been added")
            if item.get('sitemap_urls'):
                DataChunkProcess.objects.bulk_create([DataChunkProcess(data_source=sitemap_instance, data_url=url, name=url, status=DataChunkProcess.PENDING) for url in set(item.get('sitemap_urls'))])
            send_crawl_status_to_channel_layer(project_id=project_instance.pk, ds_id=sitemap_instance.pk)
            trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=sitemap_instance.pk, billing_instance_id=None, sitemap_urls=item.get('sitemap_urls'))

    def _process_confluence(self, project_instance, space_keys_json, data, user):
        """Process Confluence data sources"""
        if space_keys_json and data.get('username'):
            encoded_api_key = base64.b64encode(data.get('api_key').encode()).decode('utf-8')
            for item in space_keys_json:
                confluence_instance = DataSource.objects.create(
                    project=project_instance,
                    data_url=data.get('confluence_url'),
                    name=item.get('space_key', []),
                    crawled_status=DataSource.PENDING,
                    type=DataSource.Confluence,
                    confluence_username=data.get('username'),
                    confluence_api_key=encoded_api_key,
                    is_fetch_attachments_enabled=item.get('key', False),
                    auto_crawl_time=item.get('url_crawl', 'never'),
                    user=user,
                )
                log_event(project=project_instance, event_type=EventLog.ADDED, user=user, message=f"Confluence {data.get('confluence_url')} has been added")
                send_crawl_status_to_channel_layer(project_id=project_instance.pk, ds_id=confluence_instance.pk)

    def _process_files(self, project_instance, request):
        """Process file uploads"""
        if request.FILES.get('hidden_files'):
            s3_instance = S3()
            folder_name = str(project_instance.id)
            for file in request.FILES.getlist('hidden_files'):
                if file.size > MAX_FILE_SIZE:
                    continue
                data_instance = DataSource.objects.create(project=project_instance, name=file.name, data_url=f'{project_instance.id}/{file.name}', crawled_status=DataSource.PENDING, type=DataSource.Uploads, user=request.user)
                log_event(project=project_instance, event_type=EventLog.ADDED, user=request.user, message=f"File {file.name} has been added")
                s3_instance.upload_file_to_s3(file, str(file.name), f'projects/{folder_name}')
                send_crawl_status_to_channel_layer(project_id=project_instance.pk, ds_id=data_instance.pk)
                trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=None)

    def _process_aws_s3(self, project_instance, aws_keys, user):
        """Process AWS S3 data sources"""
        if aws_keys:
            extract_and_load_from_s3(aws_keys_list=aws_keys, project_instance=project_instance, request_user=user, bill_instance=None)

    def _process_google_drive(self, project_instance, google_drive_keys, user):
        """Process Google Drive data sources"""
        if google_drive_keys:
            extract_and_load_from_gdrive(files_by_email=google_drive_keys, request_user=user, project_instance=project_instance, bill_instance=None)


class SuperAdminAgentDataUploadAPIView(SuperAdminAgentAPIView):
    def post(self, request, agent_id):
        """Upload data to existing super admin agent"""
        try:
            super_admin_org = Organization.objects.get(owner=-1)
            agent = Project.objects.get(id=agent_id, organization=super_admin_org, is_sa_agent=True, is_active=True)

            self._process_data_sources(agent, request)

            return Response({'message': 'Data uploaded successfully to super agent', 'agent_id': agent.id, 'agent_name': agent.name}, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Super agent not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error uploading data to super agent: {e}", exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GrantMarketplaceAccess(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def post(self, request):
        serializer = GrantSuperAgentAccessSerializer(data=request.data)

        if not serializer.is_valid():
            return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        agent_id = data['agent_id']
        org_ids = data.get('org_ids', [])
        plan_ids = data.get('plan_ids', [])
        visible_to_all = data.get('visible_to_all')

        try:
            agent = Project.objects.get(id=agent_id, is_sa_agent=True, is_active=True)
            results = {}

            if org_ids:
                existing_ids = set(agent.allowed_organizations.values_list('id', flat=True))
                new_ids = [oid for oid in org_ids if oid not in existing_ids]
                if new_ids:
                    agent.allowed_organizations.add(*new_ids)
                results['orgs_granted'] = len(new_ids)

            if plan_ids:
                existing_ids = set(agent.allowed_plans.values_list('id', flat=True))
                new_ids = [pid for pid in plan_ids if pid not in existing_ids]
                if new_ids:
                    agent.allowed_plans.add(*new_ids)
                results['plans_granted'] = len(new_ids)

            if visible_to_all is not None:
                agent.marketplace_public = visible_to_all
                agent.save()
                results['marketplace_public'] = agent.marketplace_public
            return Response({'message': 'Marketplace access granted', **results}, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Agent not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f'Error in GrantMarketplaceAccess: {str(e)}', exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class UpdateSuperAgentSettings(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def patch(self, request, agent_id):
        try:
            agent = Project.objects.get(id=agent_id, is_sa_agent=True, is_active=True)
            settings = ProjectSetting.objects.get(project=agent)

            updated_fields = []

            # Handle agent name update
            agent_name = request.data.pop('name', None)
            if agent_name:
                agent.name = agent_name
                agent.save(update_fields=['name'])
                updated_fields.append('name')

            # Handle settings update
            if request.data:
                serializer = UpdateProjectSettingSerializer(settings, data=request.data, partial=True)
                if not serializer.is_valid():
                    return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

                serializer.save()
                updated_fields.extend(request.data.keys())

            return Response({'message': 'Settings updated successfully', 'updated_fields': updated_fields}, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Super agent not found'}, status=status.HTTP_404_NOT_FOUND)
        except ProjectSetting.DoesNotExist:
            return Response({'error': 'Agent settings not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f'Error updating super agent settings: {str(e)}', exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SuperAgentDataSourceList(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def get(self, request, agent_id):
        try:
            agent = Project.objects.get(id=agent_id, is_sa_agent=True, is_active=True)
            data_sources = DataSource.objects.filter(project=agent, is_deleted=False).order_by('-created_at')

            data_sources_list = []
            for ds in data_sources:
                data_sources_list.append({'id': ds.id, 'name': ds.name, 'type': ds.type, 'data_url': ds.data_url, 'crawled_status': ds.crawled_status, 'created_at': ds.created_at, 'updated_at': ds.updated_at})

            return Response({'data_sources': data_sources_list, 'count': len(data_sources_list)}, status=status.HTTP_200_OK)

        except Project.DoesNotExist:
            return Response({'error': 'Super agent not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f'Error fetching data sources: {str(e)}', exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
