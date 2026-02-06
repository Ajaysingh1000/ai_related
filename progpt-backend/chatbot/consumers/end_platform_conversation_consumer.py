import json
import asyncio
import logging
from . import StopConsumer
import uuid
from datetime import datetime, timezone
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from progpt_backend.common_langraph import graph
from progpt_backend.utils import get_response_messages
from projects.models import ProjectSetting, Project, ProjectMember, DataSource, ProjectMcpBinding
from accounts.models import Profile, OrganizationMember
from django.contrib.auth.models import User
from projects.models import Organization
from chatbot.models import ChatMessage, ChatConversation
from .web_utils import get_retriever, get_llm, get_cross_encoder, get_prompt_instance, generate_citation
from urllib.parse import parse_qs
from django.conf import settings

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


class EndPlatformResponseConsumer(AsyncWebsocketConsumer):

    async def connect(self):
        try:
            await self.accept()
            await self._get_scope_data()
            await self._check_permissions()
            await self._check_project_readiness()
            await self._validate_subscription()
            await self._initialize_chat_components()
            await self._setup_channel_layer()

        except Profile.DoesNotExist:
            await self.close(code=CloseCodes.PROFILE_NOT_FOUND, reason='Profile not found')
        except Exception as e:
            import traceback

            traceback.print_exc()
            logger.error(f"Unexpected error during WebSocket connect: {e}", exc_info=True)
            await self.close(code=CloseCodes.GENERIC_ERROR, reason='Connection error')

    async def _get_scope_data(self):
        self.organization_id = self.scope['url_route']['kwargs']['organization_id']
        self.user = self.scope['user']

        query_string = self.scope['query_string'].decode('utf-8')
        query_params = parse_qs(query_string)
        project_ids = query_params.get('project_id', None)  # TODO: it is single value
        self.project_id = project_ids[0] if project_ids else None

    async def _check_permissions(self):
        if not self.user.is_authenticated:
            await self.close(code=CloseCodes.PERMISSION_DENIED, reason='Authentication required')
            raise ConnectionAbortedError("Authentication required")

        user_profile = await database_sync_to_async(lambda: self.user.profile)()

        is_org_member = await database_sync_to_async(OrganizationMember.objects.filter(user=user_profile, organization_id=self.organization_id, invitation_accepted=True).exists)()

        if not is_org_member:
            await self.close(code=CloseCodes.PERMISSION_DENIED, reason='You do not have permission to access this organization')
            raise ConnectionAbortedError("Permission denied")

        accessible_project_ids = await database_sync_to_async(lambda: list(ProjectMember.objects.filter(organization_id=self.organization_id, user=user_profile, invitation_accepted=True).values_list('project_id', flat=True)))()
        self.project_ids_list = [str(pid) for pid in accessible_project_ids]
        project_ids = {str(pid) for pid in accessible_project_ids}
        public_projects = await database_sync_to_async(lambda: list(Project.objects.filter(organization_id=self.organization_id, is_public=True).values_list('id', flat=True)))()
        self.project_ids_list.extend(str(pid) for pid in public_projects)
        project_ids.update(str(pid) for pid in public_projects)
        self.project_ids_list = list(project_ids)
        if self.project_id and str(self.project_id) not in self.project_ids_list:
            await self.close(code=CloseCodes.PERMISSION_DENIED, reason='You do not have permission to access this project')
            raise ConnectionAbortedError("Permission denied")

    async def _check_project_readiness(self):
        has_mcp_enabled = await ProjectMcpBinding.objects.filter(project__in=self.project_ids_list, is_enabled=True).aexists()
        has_data_source = await DataSource.objects.filter(project__in=self.project_ids_list, crawled_status=DataSource.OK).aexists()

        if not has_mcp_enabled and not has_data_source:
            await self.close(code=CloseCodes.DATASOURCE_EMPTY, reason='Either Knowledge base is empty or data not crawled. Please connect to Admin of organization')
            raise ConnectionAbortedError("No data sources")

    async def _validate_subscription(self):

        organization = await Organization.objects.aget(id=self.organization_id)
        self.bill_instance = await Profile.objects.select_related('subscription', 'subscription__plan_name').aget(id=organization.owner)
        plan = self.bill_instance.subscription

        if self.bill_instance.is_plan_expired:
            await self.close(code=CloseCodes.PLAN_EXPIRED, reason=MESSAGES['plan-expired'])
            raise ConnectionAbortedError("Plan expired")

        # Check time-based expiry for free plans
        if datetime.now(timezone.utc) > self.bill_instance.plan_expiry_at and self.bill_instance.subscription.plan_name.name == 'free':
            self.bill_instance.is_plan_expired = True
            await self.bill_instance.asave()
            await self.close(code=CloseCodes.PLAN_EXPIRED, reason=MESSAGES['plan-expired'])
            raise ConnectionAbortedError("Free plan expired")

        # Check usage limits
        content_exceeded = int(plan.allowed_no_of_content) < int(self.bill_instance.no_of_content)
        query_exceeded = int(plan.allowed_no_of_queries) < int(self.bill_instance.no_of_queries)
        conversation_exceeded = int(plan.allowed_no_of_conversations) < int(self.bill_instance.no_of_conversations)

        if content_exceeded or query_exceeded or conversation_exceeded:
            self.bill_instance.is_query_limit_expired = True
            self.bill_instance.is_plan_expired = True
            await self.bill_instance.asave()
            limit_msg = MESSAGES['chat.content-limit'] if content_exceeded else MESSAGES['chat.query-limit'] if query_exceeded else MESSAGES['chat.conversation-limit']
            await self.close(code=CloseCodes.USAGE_LIMIT_REACHED, reason=limit_msg)
            raise ConnectionAbortedError("Usage limit reached")

    async def _initialize_chat_components(self):
        if self.project_id:
            # Case 1: Single project
            self.retriever = get_retriever(organization_id=str(self.organization_id), project_id_list=(str(self.project_id),))
            project_setting = await ProjectSetting.objects.aget(project_id=self.project_id)
            self.bot_persona = project_setting.custom_persona
        else:
            # Case 2: Multiple projects (global)
            self.retriever = get_retriever(organization_id=str(self.organization_id), project_id_list=tuple(str(pid) for pid in self.project_ids_list))
            self.bot_persona = None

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

    async def notify_attachment_crawl_status_progress(self, event) -> None:
        # print(f'✅✅✳️, notify function  got triggered: {event} ')
        ds_id = event["ds_id"]
        progress = event["progress"]
        await self.send(text_data=json.dumps({"type": "status_attachment_progress", "ds_id": ds_id, "progress": progress}))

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

    async def receive(self, text_data):
        try:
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

            if not query:
                await self.send(text_data=json.dumps({'error': 'Missing required fields: query and project_id'}))
                return

            await self.channel_layer.group_send(
                self.group_name,
                {"type": "stream.message", "message": {"t": "p", "m": "Classifying your query"}},  # {"type": "value", "message": data}
            )

            self.active_task = asyncio.create_task(self.run_graph_stream(query, deep_search=deep_search, files_info=files_info))

        except ConnectionAbortedError:
            return
        except Exception as e:
            await self.send(text_data=json.dumps({'error': f'Processing error: {str(e)}'}))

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
        try:
            initial_data = {
                "query": query,
                # "organization_id": self.organization_id,
                "project_id": self.project_id or '',
                # "project_ids_list": self.project_ids_list,
                "conversation_id": str(self.conversation_id),
                "bot_persona": self.bot_persona,
                "retriever": self.retriever,
                "llm": self.llm,
                "deep_search": deep_search,
            }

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
            print(f"🔥🔥🔥 ERROR in LangGraph stream task: {e}")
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

            # Get first available project for conversation
            # first_project = Project.objects.aget(id=self.project_ids_list[0])

            self.conversation, created = ChatConversation.objects.get_or_create(
                id=self.conversation_id,
                defaults={'user': self.user, 'conversation_name': query, 'project_id': self.project_id, 'name_show': self.user.get_full_name(), 'channel': ChatConversation.Channel.END_USER_PLATFORM, 'organization_id': self.organization_id},
            )
            if created:
                self.bill_instance.no_of_conversations += 1
                self.bill_instance.save(update_fields=['no_of_conversations', 'no_of_content', 'no_of_queries'])
            else:
                self.bill_instance.save(update_fields=['no_of_content', 'no_of_queries'])

            files_attachments_urls = [f"{settings.ENVIRONMENT}/file_attachments/{self.conversation_id}/{f.get('ds_id')}/{f.get('file_name')}" for f in (kwargs.get("files_info") or []) if f.get('file_name') and f.get('ds_id')]
            if self.user.is_authenticated:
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
                # user_instance = User.objects.get(email=first_project.user.email)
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
            self.conversation.status = ChatConversation.Status.LIVE
            self.conversation.updated_at = chats.created_at
            self.conversation.save()
            chats.attachment_urls = files_attachments_urls
            chats.save()
            return chats.id
        except Exception as e:
            import traceback

            traceback.print_exc()
            print(e)
            raise e
