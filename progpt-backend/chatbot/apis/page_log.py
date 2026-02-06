from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated

from projects.models import EventLog
from chatbot.serializers import EventLogsModelSerializer
from chatbot.swagger import get_page_log_schema
from django.contrib.auth.models import User
from progpt_backend.custom_permissions import IsMainPlatformUser


class PageLogView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_page_log_schema
    def get(self, request, id):
        try:
            project_id = id
            data_source_id = request.query_params.get('data_source_id')
            event_log_instance = EventLog.objects.filter(data_source_id=data_source_id, project_id=project_id)
            serializer = EventLogsModelSerializer(event_log_instance, many=True)
            logs_data = []
            for event_log_data in serializer.data:
                if event_log_data.get('user', ''):
                    user_object = User.objects.get(id=event_log_data.get('user', ''))
                    requestUser = f'{user_object.first_name} {user_object.last_name}'
                else:
                    requestUser = ''
                log = {
                    'message': event_log_data.get('message'),
                    'date': event_log_data.get('updated_at'),
                    'type': event_log_data.get('event_type'),
                    'created_by': requestUser,
                }
                print(log)
                logs_data.append(log)
            logs_data.sort(key=lambda x: x['date'], reverse=True)
            return Response(
                {
                    'title': 'Page Logs',
                    'data': logs_data,
                    'project_id': project_id,
                    'data_source_id': data_source_id,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
