from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from projects.swagger import get_event_log_schema
from projects.models import EventLog, ProjectMember
from chatbot.serializers import EventLogsModelSerializer
from django.contrib.auth.models import User
from progpt_backend.utils import get_response_messages
from progpt_backend.custom_permissions import IsMainPlatformUser
MESSAGES = get_response_messages()


class EventLogView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @get_event_log_schema
    def get(self, request, id):
        try:
            project_id = id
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
                    {'error': MESSAGES['error.agent_not_allowed']},
                    status=status.HTTP_403_FORBIDDEN,
                )

            event_logs_instance = EventLog.objects.filter(project_id=project_id).order_by('-updated_at')
            event_logs_serializer = EventLogsModelSerializer(event_logs_instance, many=True).data

            all_logs = []
            for event_log in event_logs_serializer:
                formatted_date = event_log.get('updated_at', '')
                if event_log.get('user', ''):
                    user_object = User.objects.get(id=event_log.get('user', ''))
                    requestUser = f'{user_object.first_name} {user_object.last_name}'
                else:
                    requestUser = ''

                all_logs.append(
                    {
                        'message': event_log.get('message', ''),
                        'date': formatted_date,
                        'type': event_log.get('event_type', ''),
                        'created_by': requestUser,
                    }
                )

            return Response(
                {'all_logs': all_logs, 'project_id': project_id},
                status=status.HTTP_200_OK,
            )

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
