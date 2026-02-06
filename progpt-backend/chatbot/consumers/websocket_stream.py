import json
import os
import asyncio
import logging
from . import StopConsumer
import uuid
from datetime import datetime, timezone
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from progpt_backend.common_langraph import graph
from progpt_backend.utils import get_response_messages
from projects.models import ProjectSetting, Project, ProjectMember, DataSource, ApiKey, ProjectMcpBinding
from accounts.models import Profile, Organization
from django.contrib.auth.models import User, AnonymousUser
from chatbot.models import ChatMessage, ChatConversation
from super_admin.models import SuperAgentMap, SuperAgentCustomization
from .web_utils import get_retriever, get_llm, get_cross_encoder, get_prompt_instance, generate_citation
from urllib.parse import parse_qs
from progpt_backend.utils import decrypt_data
from progpt_backend.aws import S3
from progpt_backend.llm.celery import q1_process, trigger_lambda, LambdaEvent
from django.conf import settings

s3_instance = S3()
from progpt_backend.performance_logger import log
from progpt_backend.utils import log_event
from projects.models import EventLog

logger = logging.getLogger(__name__)
MESSAGES = get_response_messages()


class CloseCodes:
    GENERIC_ERROR = 4000
    PROJECT_NOT_FOUND = 4001
    PROFILE_NOT_FOUND = 4002
    PERMISSION_DENIED = 4003
    DATASOURCE_EMPTY = 4004
    PLAN_EXPIRED = 4005
    USAGE_LIMIT_REACHED = 4006
    SHARE_LINK_EXPIRED = 4007


class GraphStreamConsumer(AsyncWebsocketConsumer):

    async def connect(self):
        try:
            await self.accept()
            await self._get_scope_data()
            await self._check_permissions()
            await self._check_project_readiness()
            await self._validate_subscription()
            await self._initialize_chat_components()
            await self._setup_channel_layer()

        except (Project.DoesNotExist, ProjectSetting.DoesNotExist):
            await self.send(text_data=json.dumps({"t": "e", "m": "Project not found"}))
            await self.close(code=CloseCodes.PROJECT_NOT_FOUND, reason='Project not found')
        except Profile.DoesNotExist:
            await self.send(text_data=json.dumps({"t": "e", "m": "Profile not found"}))
            await self.close(code=CloseCodes.PROFILE_NOT_FOUND, reason='Profile not found')
        except Organization.DoesNotExist:
            await self.send(text_data=json.dumps({"t": "e", "m": "Organization not found"}))
            await self.close(code=CloseCodes.PROFILE_NOT_FOUND, reason='Organization not found')
        except Exception as e:
            logger.error(f"Unexpected error during WebSocket connect: {e}", exc_info=True)
            await self.send(text_data=json.dumps({"t": "e", "m": str(e)}))
            await self.close(code=CloseCodes.GENERIC_ERROR, reason='Connection error')

    async def _get_scope_data(self):
        self.project_id = self.scope['url_route']['kwargs']['project_id']
        self.user = self.scope['user']
        self.project = await Project.objects.select_related('organization').aget(id=self.project_id)
        self.project_setting = await ProjectSetting.objects.aget(project=self.project)
        self.original_project_setting = self.project_setting
        if self.project.is_sa_agent:
            if not self.project.is_active:
                await self.send(text_data=json.dumps({"t": "e", "m": "Project not found"}))
                await self.close(code=CloseCodes.PROJECT_NOT_FOUND, reason='Project not found')
                return
            if isinstance(self.user, ApiKey):
                org_id = self.scope.get('org_id')
                if not org_id:
                    await self.send(text_data=json.dumps({"t": "e", "m": "Organization ID required for super agent"}))
                    await self.close(code=CloseCodes.GENERIC_ERROR, reason='Organization ID required for super agent')
                    return
            else:
                user_profile = await Profile.objects.select_related('last_selected_organization').aget(user=self.user)
                org_id = user_profile.last_selected_organization.id
            self.org = await Organization.objects.aget(id=org_id)
            self.sa_agent_map = await SuperAgentMap.objects.select_related('custom_settings').aget(agent=self.project, assigned_orgs_id=org_id)
            if not self.sa_agent_map:
                await self.send(text_data=json.dumps({"t": "e", "m": "You do not added or have permission to access this project"}))
                await self.close(code=CloseCodes.PERMISSION_DENIED, reason='You do not added or have permission to access this project')
                return
            if self.sa_agent_map.custom_settings_id:
                self.project_setting = await SuperAgentCustomization.objects.aget(id=self.sa_agent_map.custom_settings_id)

    async def _check_permissions(self):
        if self.project_setting.is_sharing_enabled:
            if isinstance(self.user, ApiKey):
                return
            if self.scope['have_ref'] and isinstance(self.user, AnonymousUser):
                # await self.send(text_data=json.dumps({"t": "e", "m": "Your shared link token has expired or been updated. Please continue the conversation using the new link."}))
                await self.close(code=CloseCodes.SHARE_LINK_EXPIRED, reason='token expired')
                return
            return

        if not self.user.is_authenticated:
            await self.send(text_data=json.dumps({"t": "e", "m": "Authentication required"}))
            await self.close(code=CloseCodes.PERMISSION_DENIED, reason='Authentication required')
            # raise ConnectionAbortedError("Authentication required")
            return

        user_profile = await database_sync_to_async(lambda: self.user.profile)()
        user_org = await database_sync_to_async(lambda: user_profile.last_selected_organization)()
        if not user_org:
            await self.send(text_data=json.dumps({"t": "e", "m": "No organization selected"}))
            await self.close(code=CloseCodes.PERMISSION_DENIED, reason='No organization selected')
            return
        self.user_org = user_org

        # Check if user is a project member
        member_exists = await ProjectMember.objects.filter(project_id=self.project_id, user=user_profile, invitation_accepted=True).aexists()

        # Check if user has access to super agent
        super_agent_access = False
        if not member_exists:
            super_agent_access = await SuperAgentMap.objects.filter(agent_id=self.project_id, assigned_orgs=self.user_org).aexists()

        if not member_exists and not super_agent_access:
            await self.send(text_data=json.dumps({"t": "e", "m": "You do not have permission to access this project"}))
            await self.close(code=CloseCodes.PERMISSION_DENIED, reason='You do not have permission to access this project')
            # raise ConnectionAbortedError("Permission denied")
            return

    async def _check_project_readiness(self):
        has_datasources = await DataSource.objects.filter(project=self.project).aexists()
        has_mcp_enabled = await ProjectMcpBinding.objects.filter(project=self.project, is_enabled=True).aexists()

        if not has_datasources and not has_mcp_enabled:
            await self.send(text_data=json.dumps({"t": "e", "m": "Knowledge base is empty. Please add data source to get response"}))
            await self.close(code=CloseCodes.DATASOURCE_EMPTY, reason='Knowledge base is empty. Please add data source to get response')
            # raise ConnectionAbortedError("No data sources")
            return

    async def _validate_subscription(self):
        # For super agents, check user's organization billing instead of project owner
        if self.project.is_sa_agent:
            if not self.project.is_active:
                await self.send(text_data=json.dumps({"t": "e", "m": "Project not found"}))
                await self.close(code=CloseCodes.PROJECT_NOT_FOUND, reason="Project not found")
                return
            if isinstance(self.user, ApiKey):
                self.bill_instance = await Profile.objects.select_related('subscription', 'subscription__plan_name').aget(id=self.org.owner)
            elif self.user.is_authenticated:
                if not self.user_org:
                    await self.send(text_data=json.dumps({"t": "e", "m": "No organization selected for super agent access"}))
                    await self.close(code=CloseCodes.PERMISSION_DENIED, reason='No organization selected')
                    return
                self.bill_instance = await Profile.objects.select_related('subscription', 'subscription__plan_name').aget(id=self.user_org.owner)
        else:
            self.bill_instance = await Profile.objects.select_related('subscription', 'subscription__plan_name').aget(id=self.project.organization.owner)
        plan = self.bill_instance.subscription

        if self.bill_instance.is_plan_expired:
            await self.send(text_data=json.dumps({"t": "e", "m": MESSAGES['plan-expired']}))
            await self.close(code=CloseCodes.PLAN_EXPIRED, reason=MESSAGES['plan-expired'])
            # raise ConnectionAbortedError("Plan expired")
            return

        # Check time-based expiry for free plans
        if datetime.now(timezone.utc) > self.bill_instance.plan_expiry_at and self.bill_instance.subscription.plan_name.name == 'free':
            self.bill_instance.is_plan_expired = True
            await self.bill_instance.asave()
            await self.send(text_data=json.dumps({"t": "e", "m": MESSAGES['plan-expired']}))
            await self.close(code=CloseCodes.PLAN_EXPIRED, reason=MESSAGES['plan-expired'])
            # raise ConnectionAbortedError("Free plan expired")
            return

        # Check usage limits
        content_exceeded = int(plan.allowed_no_of_content) < int(self.bill_instance.no_of_content)
        query_exceeded = int(plan.allowed_no_of_queries) < int(self.bill_instance.no_of_queries)
        conversation_exceeded = int(plan.allowed_no_of_conversations) < int(self.bill_instance.no_of_conversations)

        if content_exceeded or query_exceeded or conversation_exceeded:
            self.bill_instance.is_query_limit_expired = True
            self.bill_instance.is_plan_expired = True
            await self.bill_instance.asave()
            limit_msg = MESSAGES['chat.content-limit'] if content_exceeded else MESSAGES['chat.query-limit'] if query_exceeded else MESSAGES['chat.conversation-limit']
            await self.send(text_data=json.dumps({"t": "e", "m": limit_msg}))
            await self.close(code=CloseCodes.USAGE_LIMIT_REACHED, reason=limit_msg)
            # raise ConnectionAbortedError("Usage limit reached")
            return

    async def _initialize_chat_components(self):
        self.retriever = get_retriever(
            organization_id=str(self.project.organization.id),
            project_id_list=(
                str(
                    self.project_id,
                )
            ),
        )
        self.bot_persona = self.original_project_setting.custom_persona
        self.llm = get_llm()
        self.cross_encoder = get_cross_encoder()
        self.prompt = get_prompt_instance()

    async def _setup_channel_layer(self):
        query_string = self.scope['query_string'].decode('utf-8')
        query_params = parse_qs(query_string)
        c_id_list = query_params.get('c_id', [])
        self.conversation_id = c_id_list[0] if c_id_list else str(uuid.uuid4())
        self.group_name = f"chats_{self.conversation_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)

    async def disconnect(self, close_code):
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        if hasattr(self, 'active_task') and self.active_task and not self.active_task.done():
            self.active_task.cancel()
        raise StopConsumer()

    async def change_group(self, conv_id=None):
        if self.conversation_id == conv_id:
            return

        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        if not conv_id:
            self.conversation_id = str(uuid.uuid4())
            self.group_name = f"chats_{self.conversation_id}"
            await self.channel_layer.group_add(self.group_name, self.channel_name)
            return

        elif self.conversation_id != conv_id:
            self.conversation_id = conv_id
            self.group_name = f"chats_{self.conversation_id}"
            await self.channel_layer.group_add(self.group_name, self.channel_name)

    async def _check_for_share_link(self):
        if isinstance(self.user, ApiKey):
            if self.project.is_sa_agent:
                if self.project_setting.is_sharing_enabled:
                    return
                else:
                    await self.send(text_data=json.dumps({"t": "e", "m": 'Shared link is not enabled'}))
                    await self.close(code=CloseCodes.GENERIC_ERROR, reason='Shared link is not enabled')
                    return
            self.project_setting = await ProjectSetting.objects.aget(project=self.project)
            if not self.project_setting.is_sharing_enabled:
                await self.send(text_data=json.dumps({"t": "e", "m": 'Shared link is not enabled'}))
                await self.close(code=CloseCodes.GENERIC_ERROR, reason='Shared link is not enabled')
            if self.scope['shared_ref']:
                try:
                    custom_token = decrypt_data(self.scope['shared_ref'])
                    user = await database_sync_to_async(ApiKey.objects.get)(key=custom_token)
                except Exception as e:
                    await self.close(code=CloseCodes.SHARE_LINK_EXPIRED, reason='Shared link token has expired or been updated')

    async def receive(self, text_data):
        try:
            await self._check_for_share_link()
            await self._validate_subscription()
            data = json.loads(text_data)
            query = data.get('query')
            conv_id = data.get('conversation_id', None)
            attached_files = data.get('start_attached_files', None)
            deep_search = data.get('deep_search', False)
            files_info = data.get('files_info', None)

            await self.change_group(conv_id=conv_id)
            if attached_files:
                await self.send(text_data=json.dumps({'conversation_id': self.conversation_id}))
                return
                # await self.save_attached_file(attached_files=attached_files)
                # return

            if not query:
                await self.send(text_data=json.dumps({'error': 'Missing required fields: query and project_id'}))
                return

            await self.channel_layer.group_send(
                self.group_name,
                {"type": "stream.message", "message": {"t": "p", "m": "Analyzing your query"}},  # {"type": "value", "message": data}
            )
            print("deep serach ", deep_search)

            self.active_task = asyncio.create_task(self.run_graph_stream(query, deep_search=deep_search, files_info=files_info))

        except ConnectionAbortedError:
            return
        except Exception as e:
            await self.send(text_data=json.dumps({'error': f'Processing error: {str(e)}'}))

    async def notify_attachment_crawl_status_progress(self, event) -> None:
        # print(f'✅✅✳️, notify function  got triggered: {event} ')
        ds_id = event["ds_id"]
        progress = event["progress"]
        await self.send(text_data=json.dumps({"type": "status_attachment_progress", "ds_id": ds_id, "progress": progress}))

    # @database_sync_to_async
    # def save_attached_file(self, attached_files):
    #     try:
    #         for file in attached_files:
    #             data_instance = DataSource(
    #                 project=None,
    #                 name=file.get('name'),
    #                 data_url=f'file_attachments/{self.conversation_id}/{file.get("name")}',
    #                 crawled_status=DataSource.PENDING,
    #                 type=DataSource.File_Attachment,
    #                 updated_at=datetime.now(),
    #                 created_at=datetime.now(),
    #                 user=self.user,
    #                 organization=self.project.organization
    #             )
    #             data_instance.save()

    #             log_event(
    #                 project=None,
    #                 event_type=EventLog.ADDED,
    #                 user=self.user,
    #                 message=f"File Attachments {file.get('name')} has been added, {self.conversation_id}",
    #             )

    #             s3_instance.upload_file_to_s3(binary_file=file, filename=str(file.get('name')), key=f'file_attachments/{str(self.conversation_id)}')
    #             trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=self.bill_instance.pk, conversation_id =self.conversation_id)

    #             # send to websocket this is file has started

    #     except Exception as e:
    #         logger.error(f"Error saving attached file: {e}", exc_info=True)

    # def validate_file(self, file):
    #     pass
    # base_dir = os.path.join(settings.MEDIA_ROOT, 'file_attachments', str(self.conversation_id))
    # file_path = os.path.join(base_dir, file.name)
    # with open(file_path, 'wb+') as destination:
    #     for chunk in file.chunks():
    #         destination.write(chunk)

    # # Validate file for corruption and password protection
    # validation_result = FileValidator.validate_file(file_path, file.name)

    # if validation_result['is_corrupt']:
    #     error_message = "Unable to process the file"
    #     data_instance = create_error_data_instance(file.name, project_instance, request_user, error_message, "files")
    #     data_instance.save()
    #     log_event(
    #         project=project_instance,
    #         event_type=EventLog.ADDED,
    #         user=request_user,
    #         message=f"File {file.name} has been added",
    #     )
    #     send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
    #     continue

    # if validation_result['is_password_protected']:
    #     error_message = "Unable to read protected file"
    #     data_instance = create_error_data_instance(file.name, project_instance, request_user, error_message, "files")
    #     data_instance.save()
    #     log_event(
    #         project=project_instance,
    #         event_type=EventLog.ADDED,
    #         user=request_user,
    #         message=f"File {file.name} has been added",
    #     )
    #     send_crawl_status_to_channel_layer(ds_id=data_instance.pk, project_id=project_instance.pk)
    #     continue

    # file.seek(0)

    async def stream_file_attachment_progress(self, event):
        pass

    async def stream_message(self, event):
        if event.get("source"):
            await self.send(text_data=json.dumps(event["source"]))
            return
        message = event["message"]
        await self.send(text_data=json.dumps(message))

    async def run_graph_stream(self, query: str, **kwargs):
        BUFFER_SIZE = 5
        token_buffer = []
        full_response_parts = []
        docs = None
        greetings_flag = False
        deep_search = kwargs.get('deep_search', False)
        print("run ", kwargs)

        try:
            initial_data = {
                "query": query,
                "project_id": self.project_id,
                "conversation_id": str(self.conversation_id),
                "bot_persona": self.bot_persona,
                "retriever": self.retriever,
                "llm": self.llm,
                "deep_search": deep_search,
            }

            try:
                for chunk in graph.stream(initial_data, stream_mode=["messages", "values", "custom"]):
                    stream_type, data = chunk

                    if stream_type == "messages":
                        message_chunk, metadata = data
                        if message_chunk.content and (metadata.get('langgraph_node', '') == 'generate_answer' or metadata.get('langgraph_node', '') == 'mcp_agent'):
                            token = message_chunk.content
                            token_buffer.append(token)
                            full_response_parts.append(token)

                            if len(token_buffer) >= BUFFER_SIZE:
                                chunk_to_send = "".join(token_buffer)
                                await self.channel_layer.group_send(
                                    self.group_name,
                                    {"type": "stream.message", "message": {"t": "v", "m": chunk_to_send}},  # {"type": "value", "message": chunk_to_send}
                                )
                                token_buffer.clear()

                    elif stream_type == "custom":
                        await self.channel_layer.group_send(
                            self.group_name,
                            {"type": "stream.message", "message": data},  # {"type": "value", "message": data}
                        )

                    elif stream_type == "values":

                        # Handle greetings and non-document queries more efficiently
                        category = data.get('category', {})
                        if category.get('other') == 'False':
                            answer = category.get('answer', '')
                            await self.channel_layer.group_send(self.group_name, {"type": "stream.message", "message": {"t": "v", "m": answer}})  # {"type": "value", "message": answer}
                            response_text = answer
                            greetings_flag = True

                        ### To extract the source documents for citation generation
                        docs = data.get('docs')
            except Exception as e:
                logger.error(f"🔥🔥🔥 ERROR in LangGraph stream iteration: {e}", exc_info=True)
                await self.channel_layer.group_send(
                    self.group_name,
                    {"type": "stream.message", "message": {"t": "e", "m": str(e)}},  # {"type": "error", "message": str(e)}
                )
            if token_buffer:
                final_chunk = "".join(token_buffer)
                await self.channel_layer.group_send(
                    self.group_name,
                    {"type": "stream.message", "message": {"t": "v", "m": final_chunk}},  # {"type": "value", "message": final_chunk}
                )

            await self.channel_layer.group_send(self.group_name, {"type": "stream.message", "message": {"t": "v", "m": "[END_OF_STREAM]"}})

            formatted_response = await generate_citation(ranked_docs=docs or [])
            formatted_response['conversation_id'] = str(self.conversation_id)

            if not greetings_flag:
                response_text = ''.join(full_response_parts)

            message_id = await self.save_conversation(formatted_response, response_text, query, **kwargs)
            formatted_response['message_id'] = str(message_id)

            await self.channel_layer.group_send(self.group_name, {"type": "stream.message", "source": formatted_response})

        except Exception as e:
            logger.error(f"🔥🔥🔥 ERROR in LangGraph stream task: {e}", exc_info=True)
            await self.channel_layer.group_send(
                self.group_name,
                {"type": "stream.message", "message": {"t": "e", "m": str(e)}},  # {"type": "error", "message": str(e)}
            )

    @database_sync_to_async
    def save_conversation(self, chat_response, bot_message, query, **kwargs):
        try:
            noContent = len(bot_message.split()) + len(query.split())

            self.bill_instance.no_of_content = int(self.bill_instance.no_of_content) + noContent
            self.bill_instance.no_of_queries = int(self.bill_instance.no_of_queries) + 1

            if hasattr(self.user, 'is_authenticated') and self.user.is_authenticated:

                org_id = self.user_org.id if self.project.is_sa_agent else self.project.organization.id
                self.conversation, created = ChatConversation.objects.get_or_create(
                    id=self.conversation_id,
                    defaults={
                        'user': self.user,
                        'conversation_name': query,
                        'project': self.project,
                        'name_show': self.user.get_full_name(),
                        'organization_id': org_id,
                        'super_agent_map': self.sa_agent_map if self.project.is_sa_agent else None,
                    },
                )
            else:
                org_id = self.org.id if self.project.is_sa_agent else self.project.organization.id
                self.conversation, created = ChatConversation.objects.get_or_create(
                    id=self.conversation_id,
                    defaults={
                        'user': self.project.user,
                        'conversation_name': query,
                        'project': self.project,
                        'name_show': 'Anonymous',
                        'channel': ChatConversation.Channel.CHAT_PAGE,
                        'organization_id': org_id,
                        'super_agent_map': self.sa_agent_map if self.project.is_sa_agent else None,
                    },
                )
            if created:
                self.bill_instance.no_of_conversations += 1
                self.bill_instance.save(update_fields=['no_of_conversations', 'no_of_content', 'no_of_queries'])
            else:
                self.bill_instance.save(update_fields=['no_of_content', 'no_of_queries'])

            files_attachments_urls = [f"{settings.ENVIRONMENT}/file_attachments/{self.conversation_id}/{f.get('ds_id')}/{f.get('file_name')}" for f in (kwargs.get("files_info") or []) if f.get('file_name') and f.get('ds_id')]
            if hasattr(self.user, 'is_authenticated') and self.user.is_authenticated:
                chats = ChatMessage(
                    conversation=self.conversation,
                    user_message=query,
                    bot_message={
                        'bot_message': bot_message,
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
                    },
                    user=self.user,
                )
            else:
                user_instance = User.objects.get(email=self.project.user.email)
                chats = ChatMessage(
                    conversation=self.conversation,
                    user_message=query,
                    bot_message={
                        'bot_message': bot_message,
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
                    },
                    user=user_instance,
                )
            self.conversation.status = ChatConversation.Status.LIVE
            self.conversation.updated_at = chats.created_at
            self.conversation.save()
            chats.attachment_urls = files_attachments_urls
            chats.save()
            return chats.id

        except Exception as e:
            logger.error(f"🔥🔥🔥 ERROR in saving conversation: {e}", exc_info=True)
            self.close(code=1011, reason="Internal server error")
            return None
