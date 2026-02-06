from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from progpt_backend.custom_permissions import IsMainPlatformUser
from accounts.models import Profile, OrganizationMember
from projects.models import Project, ProjectMember, ProjectSetting, ApiKey, ChatBotConfiguration
from chatbot.models import ChatConversation, ProjectLead, ChatMessage
from django.db.models import Count, Q, F, Value, CharField
from django.db.models.functions import Concat
from datetime import datetime, timedelta, date, time
from django.utils import timezone


class DashboardStatsView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get(self, request, organization_id):
        try:
            try:
                profile = Profile.objects.get(user=request.user)
            except Profile.DoesNotExist:
                return Response({'error': 'User profile not found'}, status=status.HTTP_404_NOT_FOUND)

            # Verify user belongs to organization
            org_member = OrganizationMember.objects.filter(organization_id=organization_id, user=profile, invitation_accepted=True).first()

            if not org_member:
                return Response({'error': 'Not authorized'}, status=status.HTTP_403_FORBIDDEN)

            # Calculate date ranges
            now = timezone.now()
            last_month_start = now - timedelta(days=30)
            last_week_start = now - timedelta(days=7)
            this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

            # Active AI Agents (Projects)
            total_agents = Project.objects.filter(organization_id=organization_id).count()
            agents_last_month = Project.objects.filter(organization_id=organization_id, created_at__lt=last_month_start).count()
            agents_growth = ((total_agents - agents_last_month) / agents_last_month * 100) if agents_last_month > 0 else (100 if total_agents > 0 else 0)

            # Conversations
            total_conversations = ChatConversation.objects.filter(organization_id=organization_id).count()
            conversations_last_week = ChatConversation.objects.filter(organization_id=organization_id, created_at__lt=last_week_start).count()
            conversations_growth = ((total_conversations - conversations_last_week) / conversations_last_week * 100) if conversations_last_week > 0 else (100 if total_conversations > 0 else 0)

            # Team Members
            total_members = OrganizationMember.objects.filter(organization_id=organization_id, invitation_accepted=True).count()
            members_this_month = OrganizationMember.objects.filter(organization_id=organization_id, invitation_accepted=True, added_to_organization__gte=this_month_start).count()

            # Tasks Automated with Lead Information
            org_projects = Project.objects.filter(organization_id=organization_id)
            total_leads = ProjectLead.objects.filter(project__in=org_projects).count()
            leads_this_month = ProjectLead.objects.filter(project__in=org_projects, created_at__gte=this_month_start).count()
            leads_last_month = ProjectLead.objects.filter(project__in=org_projects, created_at__lt=last_month_start).count()
            tasks_efficiency = ((total_leads - leads_last_month) / leads_last_month * 100) if leads_last_month > 0 else (100 if total_leads > 0 else 0)

            # Recent AI Agents ordered by conversation count
            recent_agents = Project.objects.filter(organization_id=organization_id).annotate(conversation_count=Count('chatconversation')).select_related().order_by('-conversation_count')[:3]

            agents_list = []
            for agent in recent_agents:
                # Last active
                last_conversation = ChatConversation.objects.filter(project=agent).order_by('-updated_at').first()
                last_active = self._format_time_ago(last_conversation.updated_at) if last_conversation else 'Never'

                # Deployment info
                deployment_info = self._get_deployment_info(agent)

                persona_type = 'custom'
                try:
                    settings = ProjectSetting.objects.get(project=agent)
                    persona_type = settings.custom_persona_type or 'custom'
                except ProjectSetting.DoesNotExist:
                    pass

                agents_list.append(
                    {
                        'id': str(agent.id),
                        'name': agent.name,
                        'conversations': agent.conversation_count,
                        'last_active': last_active,
                        'persona_type': persona_type,
                        'deployment_status': deployment_info['status'],
                        'deployment_message': deployment_info['message'],
                    }
                )

            # Current user and activity data
            date_filter = request.query_params.get('date', 'today')
            step_size = int(request.query_params.get('step_size', 1))

            deployed_agents = ProjectMember.objects.filter(user=profile, project__organization_id=organization_id, invitation_accepted=True).select_related('project')

            is_user_active = deployed_agents.exists()

            activity_data = []
            if is_user_active:
                for member in deployed_agents:
                    project_activity = self._days_activity_data(member.project.id, date_filter, step_size)
                    activity_data.append({'project_id': str(member.project.id), 'project_name': member.project.name, 'activity': project_activity})

            # Get organization owner
            org_owner = OrganizationMember.objects.filter(organization_id=organization_id, role=OrganizationMember.OWNER, invitation_accepted=True).select_related('user__user').first()

            owner_name = 'Unknown'
            if org_owner and org_owner.user:
                owner_name = f"{org_owner.user.user.first_name} {org_owner.user.user.last_name}".strip() or org_owner.user.user.email

            return Response(
                {
                    'stats': {
                        'active_agents': {'count': total_agents, 'growth': f'+{round(agents_growth, 0)}%' if agents_growth > 0 else f'{round(agents_growth, 0)}%', 'label': 'from last month'},
                        'conversations': {'count': total_conversations, 'growth': f'+{round(conversations_growth, 0)}%' if conversations_growth > 0 else f'{round(conversations_growth, 0)}%', 'label': 'from last week'},
                        'team_members': {'count': total_members, 'growth': f'+{members_this_month}' if members_this_month > 0 else '0', 'label': 'new this month'},
                        'tasks_automated': {'count': total_leads, 'growth': f'+{round(tasks_efficiency, 0)}%' if tasks_efficiency > 0 else f'{round(tasks_efficiency, 0)}%', 'label': 'gain this month', 'new_this_month': leads_this_month},
                    },
                    'recent_agents': agents_list,
                    'owner_name': owner_name,
                    'user_activity_data': activity_data,
                },
                status=status.HTTP_200_OK,
            )

        except Profile.DoesNotExist:
            return Response({'error': 'Profile not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def _format_time_ago(self, dt):
        """Format datetime to human readable time ago"""
        now = timezone.now()
        diff = now - dt

        if diff.days > 0:
            return f'{diff.days} day{"s" if diff.days > 1 else ""} ago'
        elif diff.seconds >= 3600:
            hours = diff.seconds // 3600
            return f'{hours} hour{"s" if hours > 1 else ""} ago'
        elif diff.seconds >= 60:
            minutes = diff.seconds // 60
            return f'{minutes} min ago'
        else:
            return 'Just now'

    def _days_activity_data(self, project_id, date_filter, step_size=1):
        try:
            req_date = date.today()
            if date_filter != 'today':
                if isinstance(date_filter, str):
                    try:
                        req_date = datetime.strptime(date_filter, '%Y-%m-%d').date()
                    except ValueError:
                        raise ValueError("Custom date must be in 'YYYY-MM-DD' format")

            all_chat_messages = ChatMessage.objects.filter(conversation__project_id=project_id, created_at__date=req_date)

            peak_hours = []
            for i in range(0, 24, step_size):
                start_time = time(i, 0, 0)
                end_time = time((i + step_size) % 24, 0, 0)
                message_count = (
                    all_chat_messages.filter(created_at__time__gte=start_time, created_at__time__lt=end_time, conversation_id__isnull=False, user_id__isnull=False).annotate(pair=Concat(F('conversation_id'), Value('_'), F('user_id'), output_field=CharField())).values('pair').distinct().count()
                )
                peak_hours.append({'time': start_time.strftime('%H:%M'), 'count': message_count})

            return peak_hours
        except Exception as e:
            raise Exception(f'Error(days_activity): {str(e)}')

    def _get_deployment_info(self, project):
        platforms = []
        try:
            settings = ProjectSetting.objects.get(project=project)

            if settings.is_sharing_enabled:
                platforms.append('Shared Link')
            if settings.is_embedded_enabled:
                platforms.append('Website')
            if settings.mobile_bot_enabled:
                platforms.append('Mobile App')
            if ApiKey.objects.filter(project=project, api_type=ApiKey.SLACK).exists():
                platforms.append('Slack')
            if ChatBotConfiguration.objects.filter(project=project).exists():
                platforms.append('MS Teams')
        except ProjectSetting.DoesNotExist:
            pass

        deployment_status = 'active' if platforms else 'inactive'
        message = f"This agent is deployed on: {', '.join(platforms)}" if platforms else "This agent is not deployed on any platform"

        return {'status': deployment_status, 'platforms': platforms, 'message': message}
