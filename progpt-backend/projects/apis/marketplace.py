from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from accounts.models import Organization, OrganizationMember
from projects.models import Project, ProjectMember, Tag, DataSource
from projects.utils.visibility_utils import get_visible_agents_for_organization
from accounts.models import Profile
from django.db import transaction
from django.db import models
from django.db.models import Case, When, Value, CharField, BooleanField, Q, Exists, OuterRef, Count
from progpt_backend.custom_permissions import IsMainPlatformUser
from super_admin.models import SuperAgentMap, SuperAgentCustomization, Ticket
from projects.models import ProjectSetting
from chatbot.models import ChatConversation
import logging
from progpt_backend.utils import get_response_messages

logger = logging.getLogger(__name__)
MESSAGES = get_response_messages()


class ListMarketPlaceAgent(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get(self, request, organization_id):
        try:
            organization = Organization.objects.get(id=organization_id)

            # Check if user is member of organization
            member = OrganizationMember.objects.filter(organization=organization, user=request.user.profile, role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN]).first()

            if not member:
                return Response({"error": "You do not have permission to perform this action"}, status=status.HTTP_403_FORBIDDEN)

            tag_filter = request.query_params.get("tag_filter")
            search_query = request.query_params.get("search")
            try:
                owner_profile = Profile.objects.get(id=organization.owner)
                org_plan = owner_profile.subscription.plan_name if owner_profile.subscription else 'free'
            except (Profile.DoesNotExist, AttributeError):
                org_plan = 'free'

            # Get all active super agents with at least one 'ok' status knowledge base
            agents = Project.objects.filter(is_sa_agent=True, is_active=True).filter(Exists(DataSource.objects.filter(project_id=OuterRef('pk'), is_deleted=False, crawled_status=DataSource.OK)))

            if tag_filter:
                tag_names = [t.strip().lower() for t in tag_filter.split(',') if t.strip()]
                if tag_names:
                    agents = agents.filter(tags__name__in=tag_names).distinct()

            if search_query:
                agents = agents.filter(name__icontains=search_query)

            # Annotate type and allowed status
            agents = (
                agents.annotate(
                    agent_type=Case(When(marketplace_public=True, then=Value('public')), default=Value('premium'), output_field=CharField()),
                    is_allowed=Case(
                        When(marketplace_public=True, then=Value(True)),
                        When(Q(allowed_organizations__id=organization.id) | Exists(Project.allowed_plans.through.objects.filter(project_id=OuterRef('pk'), plansandfeature__name=org_plan)), then=Value(True)),
                        default=Value(False),
                        output_field=BooleanField(),
                    ),
                    is_added=Exists(SuperAgentMap.objects.filter(agent_id=OuterRef('pk'), assigned_orgs_id=organization.id)),
                )
                .prefetch_related('tags')
                .order_by('-created_at')
            )

            agent_ids = list(agents.values_list('id', flat=True))
            project_settings = {ps.project_id: ps for ps in ProjectSetting.objects.filter(project_id__in=agent_ids)}
            deployment_counts = {item['agent_id']: item['count'] for item in SuperAgentMap.objects.filter(agent_id__in=agent_ids).values('agent_id').annotate(count=models.Count('id'))}
            conversation_counts = {item['project_id']: item['count'] for item in ChatConversation.objects.filter(project_id__in=agent_ids).values('project_id').annotate(count=Count('id'))}

            agents_data = []
            for agent in agents:
                project_setting = project_settings.get(agent.id)
                custom_persona_type = project_setting.custom_persona_type if project_setting else None
                if custom_persona_type:
                    custom_persona_value = dict(ProjectSetting.PersonaCategory.choices).get(custom_persona_type, custom_persona_type)
                tag_names = list(agent.tags.values_list('name', flat=True))
                agents_data.append(
                    {
                        'id': str(agent.id),
                        'name': agent.name,
                        'category': tag_names,
                        'type': agent.agent_type,
                        'allowed': agent.is_allowed,
                        'added': agent.is_added,
                        'custom_persona_type': custom_persona_type,
                        'created_at': agent.created_at,
                        'custom_persona_value': custom_persona_value,
                        'deployed_count': deployment_counts.get(agent.id, 0),
                        'rating': float(agent.rating),
                        'conversation_count': conversation_counts.get(agent.id, 0),
                    }
                )

            # Get all unique tags by parsing JSON strings

            return Response({"agents": agents_data, "count": len(agents_data), "tags": list(Tag.objects.values_list('name', flat=True))}, status=status.HTTP_200_OK)

        except Organization.DoesNotExist:
            return Response({"error": "Organization not found"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error in ListMarketPlaceAgent: {str(e)}", exc_info=True)
            return Response({"error": "Internal server error"}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, organization_id):
        try:
            with transaction.atomic():

                # Lock organization row
                organization = Organization.objects.select_for_update().get(id=organization_id)

                # Authorization check
                member = OrganizationMember.objects.filter(organization=organization, user=request.user.profile, role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN], invitation_accepted=True).select_for_update().first()

                if not member:
                    return Response({"error": "Unauthorized"}, status=status.HTTP_403_FORBIDDEN)

                agent_id = request.data.get("agent_id")
                if not agent_id:
                    return Response({"error": "agent_id is required"}, status=status.HTTP_400_BAD_REQUEST)

                # Lock agent row
                agent = Project.objects.select_for_update().get(id=agent_id, is_sa_agent=True, is_active=True)

                project_setting = ProjectSetting.objects.select_for_update().get(project=agent)

                # Check if mapping already exists first
                mapping, created = SuperAgentMap.objects.get_or_create(agent=agent, assigned_orgs=organization, defaults={"custom_settings": None})

                # Only create customization if mapping is new
                if created:
                    customization = SuperAgentCustomization.objects.create(alias_name=project_setting.project.name)
                    mapping.custom_settings = customization
                    mapping.save()

                # Assign project members efficiently
                org_members = OrganizationMember.objects.filter(organization=organization, role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN], invitation_accepted=True).select_for_update()

                members_to_create = []
                for org_member in org_members:
                    if not ProjectMember.objects.filter(project=agent, user=org_member.user, organization=organization).exists():
                        members_to_create.append(
                            ProjectMember(
                                project=agent,
                                user=org_member.user,
                                email=org_member.user.user.email,
                                organization=organization,
                                role=(ProjectMember.ORG_OWNER if org_member.role == OrganizationMember.OWNER else ProjectMember.ORG_ADMIN),
                                invitation_accepted=True,
                            )
                        )

                if members_to_create:
                    ProjectMember.objects.bulk_create(members_to_create, ignore_conflicts=True)

                return Response({"message": "Agent assigned successfully"}, status=status.HTTP_200_OK)

        except Organization.DoesNotExist:
            return Response({"error": "Organization not found"}, status=status.HTTP_404_NOT_FOUND)

        except Project.DoesNotExist:
            return Response({"error": "Agent not found"}, status=status.HTTP_404_NOT_FOUND)

        except ProjectSetting.DoesNotExist:
            return Response({"error": "Project setting not found"}, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            logger.error(f"Error assigning agent: {str(e)}", exc_info=True)
            return Response({"error": "Failed to assign agent"}, status=status.HTTP_400_BAD_REQUEST)


class RequestSuperAgentAccess(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def post(self, request, organization_id):
        try:
            organization = Organization.objects.get(id=organization_id)

            member = OrganizationMember.objects.filter(organization=organization, user=request.user.profile, role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN], invitation_accepted=True).first()

            if not member:
                return Response({"error": "You are not a member of this organization."}, status=status.HTTP_403_FORBIDDEN)

            agent_id = request.data.get("agent_id")
            description = request.data.get("description", "")

            if not agent_id:
                return Response({"error": "agent_id is required"}, status=status.HTTP_400_BAD_REQUEST)

            agent = Project.objects.get(id=agent_id, is_sa_agent=True, is_active=True)

            if SuperAgentMap.objects.filter(agent=agent, assigned_orgs=organization).exists():
                return Response({"error": "Agent is already assigned to this organization"}, status=status.HTTP_400_BAD_REQUEST)

            Ticket.objects.create(profile=request.user.profile, contact_type=Ticket.ContactType.AGENT_REQUEST, title=f"Access request for {agent.name}", description=description or f"Requesting access to agent {agent.name} for organization {organization.name}", plan_name=str(agent_id))

            return Response({"message": "Access request submitted successfully"}, status=status.HTTP_201_CREATED)

        except Organization.DoesNotExist:
            return Response({"error": "Organization not found"}, status=status.HTTP_404_NOT_FOUND)
        except Project.DoesNotExist:
            return Response({"error": "Agent not found"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error creating agent access request: {str(e)}", exc_info=True)
            return Response({"error": "Failed to create access request"}, status=status.HTTP_400_BAD_REQUEST)


# class RemoveSuperAgentFromOrganization(APIView):
#     authentication_classes = [JWTAuthentication]
#     permission_classes = [IsAuthenticated, IsMainPlatformUser]

#     @transaction.atomic
#     def delete(self, request, agent_id):
#         """Remove super agent from specific organization by deleting SuperAgentMap"""
#         try:

#             if not agent_id:
#                 return Response({'error': 'Agent is required'}, status=status.HTTP_400_BAD_REQUEST)

#             agent = Project.objects.get(id=agent_id, is_sa_agent=True, is_active=True)
#             organization = Organization.objects.get(id=request.user.profile.last_selected_organization_id)

#             is_user_authorized = OrganizationMember.objects.filter(
#                 organization=organization,
#                 user=request.user.profile,
#                 role__in=[OrganizationMember.OWNER, OrganizationMember.ADMIN],
#                 invitation_accepted=True,
#             ).exists()

#             if not is_user_authorized:
#                 return Response(
#                     {'error': MESSAGES['error.agent_delete_permission']},
#                     status=status.HTTP_403_FORBIDDEN,
#                 )

#             agent_map = SuperAgentMap.objects.filter(agent=agent, assigned_orgs=organization).order_by('assigned_at').first()

#             if not agent_map:
#                 return Response({'error': 'Agent not assigned to this organization'}, status=status.HTTP_404_NOT_FOUND)

#             super_agent_customization = agent_map.custom_settings

#             # Delete ProjectMembers for this agent and organization
#             ProjectMember.objects.filter(project=agent, organization=organization).delete()

#             if super_agent_customization:
#                 super_agent_customization.delete()

#             agent_map.delete()

#             return Response({'message': 'Super agent removed from organization successfully'}, status=status.HTTP_200_OK)

#         except Project.DoesNotExist:
#             return Response({'error': 'Super agent not found'}, status=status.HTTP_404_NOT_FOUND)
#         except Organization.DoesNotExist:
#             return Response({'error': 'Organization not found'}, status=status.HTTP_404_NOT_FOUND)
#         except Exception as e:
#             logger.error(f'Error removing super agent from organization: {str(e)}', exc_info=True)
#             return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
