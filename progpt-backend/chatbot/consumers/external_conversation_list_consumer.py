from . import AsyncWebsocketConsumer, database_sync_to_async, ProjectMember, ChatConversation, Max, json, traceback, StopConsumer

from django.db.models import Case, When, IntegerField
from django.core.paginator import Paginator
from django.utils.timezone import localtime
from chatbot.models import ProjectLead


class ExternalConversationListConsumer(AsyncWebsocketConsumer):
    def get_query_params(self):
        query_string = self.scope.get('query_string', b'').decode()
        params = {}
        if query_string:
            params = dict(x.split('=') for x in query_string.split('&') if x)

        # Extract filter params
        project_lead_id = params.get('a_l_id', None)
        status_filter = params.get('status', None)
        channel_filter = params.get('channel', None)
        sort_by = params.get('sort_by', 'last_active')
        page = int(params.get('page', 1))
        page_size = int(params.get('page_size', 10))
        self.query_params = {'project_lead_id': project_lead_id, 'status_filter': status_filter, 'channel_filter': channel_filter, 'sort_by': sort_by, 'page': page, 'page_size': page_size}

    async def connect(self):
        self.project_id = self.scope['url_route']['kwargs']['project_id']
        user = self.scope['user']

        if user.is_anonymous:
            await self.close(code=4001, reason="Authentication required")
            return

        # Check project authorization
        is_authorized = await self.is_user_authorized(user, self.project_id)
        if not is_authorized:
            await self.close()
            return

        self.get_query_params()

        # if project_lead_id:
        #     self.group_name = f"project_lead_conversation_list_{project_lead_id}"
        #     await self.channel_layer.group_add(self.group_name, self.channel_name)
        #     await self.accept()
        #     await self.send_project_lead_conversation_list(project_lead_id)
        # else:
        self.group_name = f"external_conversation_list_{self.project_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send_conversation_list()

        return

    @database_sync_to_async
    def is_user_authorized(self, user, project_id):
        return ProjectMember.objects.filter(project_id=project_id, user=user.profile, invitation_accepted=True).exists()

    @database_sync_to_async
    def get_conversation_list(self, status_filter=None, channel_filter=None, sort_by='last_active', page=1, page_size=10, project_lead_id=None):
        query = ChatConversation.objects.filter(project_id=self.project_id, is_external=True)

        # Apply filters
        if status_filter:
            query = query.filter(status=status_filter)
        if channel_filter:
            query = query.filter(channel=channel_filter)
        if project_lead_id:
            query = query.filter(project_lead_id=project_lead_id).select_related('project_lead', 'project_lead__lead')

        # Annotate status priority
        query = query.annotate(status_priority=Case(When(status=ChatConversation.Status.LIVE, then=0), When(status=ChatConversation.Status.COMPLETED, then=1), When(status=ChatConversation.Status.SESSION_OUT, then=2), default=3, output_field=IntegerField()))

        # Sorting
        sort_mapping = {'start_time': '-created_at', '-start_time': 'created_at', 'last_active': '-updated_at', '-last_active': 'updated_at'}
        sort_field = sort_mapping.get(sort_by, '-updated_at')
        query = query.order_by(sort_field, 'status_priority')

        # Pagination
        paginator = Paginator(query, page_size)
        total_pages = paginator.num_pages

        try:
            page_obj = paginator.page(page)
        except Exception:
            # If page is out of range, deliver last page
            page_obj = paginator.page(paginator.num_pages)
            page = paginator.num_pages

        # Build response data
        conversation_data = []
        conversations_to_update = []

        for conv in page_obj:
            # Handle invalid status by setting to SESSION_OUT
            try:
                valid_statuses = [choice[0] for choice in ChatConversation.Status.choices]
                if not conv.status or conv.status not in valid_statuses:
                    conv.status = ChatConversation.Status.SESSION_OUT
                    conversations_to_update.append(conv)
            except (AttributeError, TypeError):
                # Fallback if Status.choices is not accessible
                if not conv.status:
                    conv.status = ChatConversation.Status.SESSION_OUT
                    conversations_to_update.append(conv)

            conversation_data.append(
                {
                    'conversation_id': str(conv.id),
                    'username': conv.name_show,
                    'title': conv.conversation_name,
                    'started_on': localtime(conv.created_at).isoformat() if conv.created_at else None,
                    'last_active_on': localtime(conv.updated_at).isoformat() if conv.updated_at else None,
                    'summary': conv.summary,
                    'status': conv.get_status_display(),
                    'channel': conv.get_channel_display(),
                }
            )

        # Batch update conversations with invalid status
        if conversations_to_update:
            for conv in conversations_to_update:
                conv.save(update_fields=['status'])

        # Pagination metadata
        pagination = {
            'page': page,
            'page_size': page_size,
            'total_pages': total_pages,
            'total_items': paginator.count,
            'has_next': page_obj.has_next(),
            'has_previous': page_obj.has_previous(),
            'next_page': page + 1 if page_obj.has_next() else None,
            'previous_page': page - 1 if page_obj.has_previous() else None,
        }
        result_data = {'conversations': conversation_data, 'pagination': pagination}
        if project_lead_id and len(page_obj.object_list) > 0:
            lead = page_obj[0].project_lead.lead
            result_data.update({'lead_user_name': lead.name})

        return result_data

    async def send_conversation_list(self, status_filter=None, channel_filter=None, sort_by='last_active', page=1, page_size=10, project_lead_id=None):
        result = await self.get_conversation_list(
            status_filter=self.query_params.get('status_filter'),
            channel_filter=self.query_params.get('channel_filter'),
            sort_by=self.query_params.get('sort_by', 'last_active'),
            page=self.query_params.get('page', 1),
            page_size=self.query_params.get('page_size', 10),
            project_lead_id=self.query_params.get('project_lead_id', None),
        )
        await self.send(text_data=json.dumps({'type': 'conversation_list', 'conversations': result['conversations'], 'pagination': result['pagination'], 'filters': {'status': status_filter, 'channel': channel_filter, 'sort_by': sort_by}}))

    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get('action')

        if action == 'filter':
            # Handle filtering request
            status_filter = data.get('status')
            channel_filter = data.get('channel')
            sort_by = data.get('sort_by', 'last_active')
            page = int(data.get('page', 1))
            page_size = int(data.get('page_size', 10))
            self.query_params.update({'status_filter': status_filter, 'channel_filter': channel_filter, 'sort_by': sort_by, 'page': page, 'page_size': page_size})
            await self.send_conversation_list(status_filter, channel_filter, sort_by, page, page_size)

        elif action == 'paginate':
            # Handle pagination request
            page = int(data.get('page', 1))
            page_size = int(data.get('page_size', 10))
            self.query_params.update({'page': page, 'page_size': page_size})
            await self.send_conversation_list(**self.query_params)

    async def conversation_update(self, event):
        project_lead_id = self.query_params.get('project_lead_id')
        status_filter = self.query_params.get('status_filter')
        channel_filter = self.query_params.get('channel_filter')

        if project_lead_id and not self.is_conversation_belongs_to_lead(project_lead_id, event['data']['conversation_id']):
            return

        if (status_filter and event['data']['status'] != status_filter) or (channel_filter and event['data']['channel'] != channel_filter):
            return

        await self.send_conversation_update(event['data'])

    @database_sync_to_async
    def is_conversation_belongs_to_lead(self, project_lead_id, conversation_id):
        return ChatConversation.objects.filter(project_lead_id=project_lead_id, id=conversation_id).exists()

    async def send_conversation_update(self, conversation_data):
        await self.send(text_data=json.dumps({'type': 'conversation_update', 'conversation': conversation_data}))

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)
        raise StopConsumer()

    # @database_sync_to_async
    # def get_project_lead_conversations(self, project_lead_id):
    #     return list(ChatConversation.objects.filter(project_id=self.project_id, is_external=True, project_lead_id=project_lead_id).select_related('project_lead', 'project_lead__lead').order_by('-updated_at'))

    # async def send_project_lead_conversation_list(self, project_lead_id):
    #     try:
    #         conversations = await self.get_project_lead_conversations(project_lead_id)

    #         if not conversations:
    #             await self.send(text_data=json.dumps({'type': 'project_lead_conversation_list', 'data': {}}))
    #             return

    #         lead = conversations[0].project_lead.lead
    #         data = {
    #             'lead': {
    #                 'name': lead.name,
    #                 'email': lead.email,
    #                 'phone_number': lead.phone_number,
    #             },
    #             'conversations': [
    #                 {
    #                     'conversation_id': str(conv.id),
    #                     'username': conv.name_show,
    #                     'title': conv.conversation_name,
    #                     'started_on': localtime(conv.created_at).isoformat() if conv.created_at else None,
    #                     'last_active_on': localtime(conv.updated_at).isoformat() if conv.updated_at else None,
    #                     'summary': conv.summary,
    #                     'status': conv.get_status_display(),
    #                     'channel': conv.get_channel_display(),
    #                 }
    #                 for conv in conversations
    #             ],
    #         }

    #     await self.send(text_data=json.dumps({'type': 'project_lead_conversation_list', 'data': data}))
    # except Exception as e:
    #     traceback.print_exc()
    #     await self.send(text_data=json.dumps({'type': 'error', 'error': f"Failed to load project lead conversation list: {str(e)}"}))


class HealthCheckConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.accept()
        await self.send(text_data=json.dumps({'type': 'health_check', 'data': 'Connected successfully OK !'}))

    async def receive(self, text_data=None, bytes_data=None):
        print('Received health_check', text_data)
