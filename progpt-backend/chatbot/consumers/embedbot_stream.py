import json
import uuid
import asyncio
import logging
from . import StopConsumer
from urllib.parse import parse_qs
from django.conf import settings
from accounts.models import Profile, Organization
from asgiref.sync import sync_to_async
from datetime import datetime, timezone
from channels.db import database_sync_to_async
from progpt_backend.common_langraph import graph
from projects.models import ProjectSetting, Project
from progpt_backend.utils import get_response_messages
from channels.generic.websocket import AsyncWebsocketConsumer
from chatbot.models import LeadUser, ProjectLead, ChatConversation, ChatMessage
from .web_utils import get_retriever, get_llm, get_cross_encoder, get_prompt_instance, generate_citation
from super_admin.models import SuperAgentMap


logger = logging.getLogger(__name__)
MESSAGES = get_response_messages()


class CloseCodes:
    GENERIC_ERROR = 4000
    PROJECT_NOT_FOUND = 4001
    PROFILE_NOT_FOUND = 4002
    PERMISSION_DENIED = 4003
    PLAN_EXPIRED = 4005
    USAGE_LIMIT_REACHED = 4006
    BOT_NOT_ENABLED = 4007
    LEAD_NOT_FOUND = 4008


class EmbedBotStream(AsyncWebsocketConsumer):
    async def connect(self):
        try:
            await self.accept()
            await self._get_scope_data()
            await self._check_permissions()
            await self._validate_subscription()
            await self._initialize_chat_components()
            await self._setup_channel_layer()

        except (Project.DoesNotExist, ProjectSetting.DoesNotExist):
            await self.send(text_data=json.dumps({"t": "e", "m": "Project not found"}))
            await self.close(code=CloseCodes.PROJECT_NOT_FOUND, reason='Project not found')
        except Exception as e:
            logger.error(f"Unexpected error during WebSocket connect: {e}", exc_info=True)
            await self.send(text_data=json.dumps({"t": "e", "m": str(e)}))
            await self.close(code=CloseCodes.GENERIC_ERROR, reason='Connection error')

    async def disconnect(self, close_code):
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        if hasattr(self, 'active_task') and self.active_task and not self.active_task.done():
            self.active_task.cancel()
        raise StopConsumer()

    async def _get_scope_data(self):
        self.project_id = self.scope['url_route']['kwargs']['project_id']
        self.project = await Project.objects.select_related('organization', 'user').aget(id=self.project_id)

        # Handle super agents
        if self.project.is_sa_agent:
            if not self.project.is_active:
                await self.send(text_data=json.dumps({"t": "e", "m": "Project not found"}))
                await self.close(code=CloseCodes.PROJECT_NOT_FOUND, reason="Project not found")
                return

            query_string = self.scope['query_string'].decode('utf-8')
            query_params = parse_qs(query_string)
            self.org_id = query_params.get('org_id', [])[0]

            try:
                self.super_agent_map = await SuperAgentMap.objects.select_related('custom_settings').aget(agent=self.project, assigned_orgs_id=self.org_id)
                self.project_setting = self.super_agent_map.custom_settings
            except SuperAgentMap.DoesNotExist:
                await self.send(text_data=json.dumps({"t": "e", "m": "You do not added the agent or don't have permission to access it"}))
                await self.close(code=CloseCodes.GENERIC_ERROR, reason="You do not added the agent or don't have permission to access it")
        else:
            self.project_setting = await ProjectSetting.objects.aget(project=self.project)

        self.users_email = self.project.user.email

    async def _check_permissions(self):
        headers_dict = dict(self.scope['headers'])

        app_origin = headers_dict.get(b'user-agent', None)
        if app_origin:
            self.app_origin = app_origin.decode()

        # Handle different field names for super agents vs regular projects
        project_app_name = getattr(self.project_setting, 'embed_app_name', []) or []
        mobile_bot_enabled = getattr(self.project_setting, 'mobile_bot_enabled', False)

        if app_origin not in project_app_name and not self.project_setting.is_embedded_enabled:
            await self.send(text_data=json.dumps({"t": "e", "m": "Embed bot is not enabled"}))
            await self.close(code=CloseCodes.BOT_NOT_ENABLED, reason="Embed bot is not enabled")
        elif app_origin in project_app_name and not mobile_bot_enabled:
            await self.send(text_data=json.dumps({"t": "e", "m": "Mobile bot is not enabled"}))
            await self.close(code=CloseCodes.BOT_NOT_ENABLED, reason="Mobile bot is not enabled")

    async def _validate_subscription(self):
        # Skip subscription validation for super agents
        if self.project.is_sa_agent:
            if not self.project.is_active:
                await self.send(text_data=json.dumps({"t": "e", "m": "Project not found"}))
                await self.close(code=CloseCodes.PROJECT_NOT_FOUND, reason="Project not found")
                return
            self.org = await Organization.objects.aget(id=self.org_id)
            self.bill_instance = await Profile.objects.select_related('subscription', 'subscription__plan_name').aget(id=self.org.owner)
        else:
            self.bill_instance = await Profile.objects.select_related('subscription', 'subscription__plan_name').aget(id=self.project.organization.owner)
        plan = self.bill_instance.subscription

        if self.bill_instance.is_plan_expired:
            await self.send(text_data=json.dumps({"t": "e", "m": MESSAGES['plan-expired']}))
            await self.close(code=CloseCodes.PLAN_EXPIRED, reason=MESSAGES['plan-expired'])
            return

        # Check time-based expiry for free plans
        if datetime.now(timezone.utc) > self.bill_instance.plan_expiry_at and self.bill_instance.subscription.plan_name.name == 'free':
            self.bill_instance.is_plan_expired = True
            await self.bill_instance.asave()
            await self.send(text_data=json.dumps({"t": "e", "m": MESSAGES['plan-expired']}))
            await self.close(code=CloseCodes.PLAN_EXPIRED, reason=MESSAGES['plan-expired'])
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
        # Always get custom_persona from ProjectSetting, not from custom_settings
        project_setting = await ProjectSetting.objects.aget(project=self.project)
        self.bot_persona = project_setting.custom_persona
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

    async def change_group(self, new_conversation_id):
        if self.conversation_id == new_conversation_id:
            return
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        if not new_conversation_id:
            self.conversation_id = str(uuid.uuid4())
            self.group_name = f"chats_{self.conversation_id}"
            await self.channel_layer.group_add(self.group_name, self.channel_name)
            return

        elif self.conversation_id != new_conversation_id:
            self.conversation_id = new_conversation_id
            self.group_name = f"chats_{self.conversation_id}"
            await self.channel_layer.group_add(self.group_name, self.channel_name)

    async def _check_lead(self, lead_id, new_conversation_id=None):
        self.is_collecting_leads = self.project_setting.is_collecting_leads
        self.project_lead_instance = None

        if self.is_collecting_leads and lead_id:
            try:
                lead_user = await LeadUser.objects.aget(id=lead_id)
                self.project_lead_instance, created = await ProjectLead.objects.aget_or_create(lead=lead_user, project_id=self.project_id)

                if new_conversation_id:
                    exists = await ChatConversation.objects.filter(id=new_conversation_id, project_lead=self.project_lead_instance, status=ChatConversation.Status.LIVE).aexists()
                    if exists and self.conversation_id != new_conversation_id:
                        await self.change_group(new_conversation_id)

                else:
                    conversation_id = await ChatConversation.objects.filter(project_lead=self.project_lead_instance, status=ChatConversation.Status.LIVE).order_by('-created_at').values_list('id', flat=True).afirst()
                    if conversation_id and str(conversation_id) != self.conversation_id:
                        await self.change_group(conversation_id)

            except Exception as e:
                await self.close(code=CloseCodes.LEAD_NOT_FOUND, reason="Lead not found")

    async def _is_embed_bot_enabled(self):
        # project_setting is already set correctly in _get_scope_data for both regular and super agents
        if not self.project_setting.is_embedded_enabled:
            await self.send(text_data=json.dumps({"t": "e", "m": 'Embed bot is not enabled'}))
            await self.close(code=CloseCodes.GENERIC_ERROR, reason='Embed bot is not enabled')

    async def receive(self, text_data):
        try:
            await self._is_embed_bot_enabled()
            await self._validate_subscription()
            data = json.loads(text_data)
            query = data.get('query')
            lead_id = data.get('lead_id', None)
            new_conversation_id = data.get('conversation_id', None)
            attached_files = data.get('start_attached_files', None)
            deep_search = data.get('deep_search', False)
            files_info = data.get('files_info', None)

            await self.change_group(new_conversation_id=new_conversation_id)
            lead_id and await self._check_lead(lead_id=lead_id, new_conversation_id=new_conversation_id)

            if attached_files:
                await self.send(text_data=json.dumps({'conversation_id': self.conversation_id}))
                return

            if not query:
                await self.send(text_data=json.dumps({'error': 'Missing required fields: query and project_id'}))
                return

            await self.channel_layer.group_send(
                self.group_name,
                {"type": "stream.message", "message": {"t": "p", "m": "Analyzing your query"}},  # {"type": "value", "message": data}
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
            initial_data = {"query": query, "project_id": self.project_id, "conversation_id": str(self.conversation_id), "bot_persona": self.bot_persona, "retriever": self.retriever, "llm": self.llm, "deep_search": deep_search}

            for chunk in graph.stream(initial_data, stream_mode=["messages", "values", "custom"]):
                stream_type, data = chunk

                if stream_type == "messages":
                    message_chunk, metadata = data
                    if message_chunk.content and metadata.get('langgraph_node', '') == 'generate_answer':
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
            formatted_response['unique_id'] = datetime.now().strftime('%H%M%S')

            if not greetings_flag:
                response_text = ''.join(full_response_parts)

            chat_message_id = await self.save_conversation(response_text, formatted_response, query, **kwargs)
            formatted_response['chat_message_id'] = str(chat_message_id)

            await self.channel_layer.group_send(self.group_name, {"type": "stream.message", "source": formatted_response})

        except Exception as e:
            logger.error(f"🔥🔥🔥 ERROR in LangGraph stream task for embed bot: {e}", exc_info=True)
            await self.channel_layer.group_send(
                self.group_name,
                {"type": "stream.message", "message": {"t": "e", "m": str(e)}},  # {"type": "error", "message": str(e)}
            )

    @database_sync_to_async
    def save_conversation(self, bot_response, chat_response={}, query='', **kwargs):
        try:
            noContent = len(bot_response.split()) + len(query.split())

            self.bill_instance.no_of_content = int(self.bill_instance.no_of_content) + noContent
            self.bill_instance.no_of_queries = int(self.bill_instance.no_of_queries) + 1

            if self.conversation_id and ChatConversation.objects.filter(id=self.conversation_id, status=ChatConversation.Status.SESSION_OUT).exists():
                conversation_id = None
            conversation, created = ChatConversation.objects.get_or_create(
                id=self.conversation_id,
                defaults={
                    'user': self.project.user,
                    'organization_id': self.project.organization.id if not self.project.is_sa_agent else self.org_id,
                    'super_agent_map': self.super_agent_map if self.project.is_sa_agent else None,
                    'project': self.project,
                    'conversation_name': query,
                    'name_show': "Anonymous",
                    'channel': (ChatConversation.Channel.MOBILE if self.app_origin == self.project_setting.embed_app_name else ChatConversation.Channel.CHAT_BOX),
                },
            )

            if created:
                self.bill_instance.no_of_conversations += 1
                self.bill_instance.save(update_fields=['no_of_conversations', 'no_of_content', 'no_of_queries'])
            else:
                self.bill_instance.save(update_fields=['no_of_content', 'no_of_queries'])

            files_attachments_urls = [f"{settings.ENVIRONMENT}/file_attachments/{self.conversation_id}/{f.get('ds_id')}/{f.get('file_name')}" for f in (kwargs.get("files_info") or []) if f.get('file_name') and f.get('ds_id')]

            # Save the new chat message
            bot_dict_message = {
                'bot_message': bot_response,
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
                user=self.project.user,
            )
            if created and self.project_setting.is_collecting_leads and self.project_lead_instance:
                conversation.project_lead = self.project_lead_instance
                conversation.name_show = self.project_lead_instance.lead.name
            conversation.updated_at = chat_message.created_at
            conversation.status = ChatConversation.Status.LIVE
            conversation.save()
            chat_message.attachment_urls = files_attachments_urls
            chat_message.save()
            return chat_message.id

        except Exception as e:
            logger.error(f"🔥🔥🔥 ERROR in saving embed bot conversation: {e}", exc_info=True)
            self.close(code=1011, reason="Internal server error")
            return None
