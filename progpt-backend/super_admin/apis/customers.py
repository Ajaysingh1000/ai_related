from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.db.models import Count
from django.contrib.auth.models import User
from datetime import timedelta
from django.utils import timezone
from accounts.models import Profile, Organization, OrganizationMember, FeatureAccess, PlansAndFeature
from accounts.serializers import UserSerializer
from super_admin.serializers import ProfileSerializer
from super_admin.utils import apply_filters_and_pagination
from rest_framework.permissions import IsAuthenticated
import re
from django.core.exceptions import ValidationError
from django.db import transaction
from rest_framework_simplejwt.authentication import JWTAuthentication
from super_admin.custom_permissions.super_admin_permissions import IsSuperAdminGroup
from progpt_backend.emails import SendUserEmail


class CustomerAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated, IsSuperAdminGroup]

    def slugify_org_name(self, org_name):
        slug = org_name.strip().lower()
        slug = re.sub(r'\s+', '-', slug)  # spaces → hyphens
        slug = re.sub(r'[^a-z0-9-]', '', slug)  # remove special chars
        slug = slug.strip('-')  # remove leading/trailing hyphens

        # Validate minimum length
        if len(slug) < 3:
            raise ValidationError("Organization name must be at least 3 characters when converted to subdomain")

        # Check for reserved subdomains
        reserved = ['www', 'admin', 'root', 'app', 'api', 'mail', 'ftp', 'blog', 'help', 'support']
        if slug in reserved:
            raise ValidationError(f"'{slug}' is a reserved subdomain name")

        return slug

    def get(self, request, pk=None):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            if pk:
                profile = get_object_or_404(Profile.objects.select_related('user', 'created_organization', 'subscription').annotate(member_count=Count('created_organization__organizations_name'), agent_count=Count('user__project')), pk=pk)
                serializer = ProfileSerializer(profile)
                return Response(serializer.data)

            search_fields = ['user__email', 'user__first_name', 'user__last_name']
            filter_fields = {
                'is_active': 'is_active',
                'subscription': 'subscription__plan_name__id',
            }
            ordering_fields = ['updated_at', 'user__email', 'user__first_name', 'is_active']

            queryset = Profile.objects.filter(is_end_user=False).select_related('user', 'created_organization', 'subscription').annotate(member_count=Count('created_organization__organizations_name'), agent_count=Count('user__project'))
            page, paginator = apply_filters_and_pagination(queryset, request, search_fields, filter_fields, ordering_fields, '-updated_at')

            serializer = ProfileSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def post(self, request):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)
            with transaction.atomic():

                user_serializer = UserSerializer(data=request.data)
                if not user_serializer.is_valid():
                    return Response({'error': user_serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

                email = user_serializer.validated_data.get('email').lower()
                if User.objects.filter(email=email).exists():
                    return Response({'error': 'User with this email already exists'}, status=status.HTTP_409_CONFLICT)

                org_name = user_serializer.validated_data.get('org_name')
                if not org_name:
                    return Response({'error': 'Organization name is required'}, status=status.HTTP_400_BAD_REQUEST)

                subscription_data = request.data.get('subscription', {})

                if subscription_data.get('plan_name_id') and not PlansAndFeature.objects.filter(id=subscription_data.get('plan_name_id')).exists():
                    return Response({'error': 'Invalid Plan id'}, status=status.HTTP_400_BAD_REQUEST)

                user = user_serializer.save()
                user.is_active = True
                user.save()

                profile = Profile.objects.create(user=user, free_plan_used=True, plan_created_at=timezone.now(), plan_expiry_at=timezone.now() + timedelta(days=31), is_active=True)

                defaults = {
                    'plan_name_id': subscription_data.get('plan_name_id', 1),
                    'allowed_no_of_projects': subscription_data.get('allowed_no_of_projects', 1),
                    'allowed_no_of_content': subscription_data.get('allowed_no_of_content', 1000000),
                    'allowed_no_of_queries': subscription_data.get('allowed_no_of_queries', 100),
                    'allowed_no_of_suburls': subscription_data.get('allowed_no_of_suburls', 0),
                    'allowed_no_of_conversations': subscription_data.get('allowed_no_of_conversations', 10),
                    'allowed_no_of_members': subscription_data.get('allowed_no_of_members', 1),
                    'plan_data_message': subscription_data.get('plan_data_message', {}),
                    'sub_text': subscription_data.get('sub_text', '{"message": []}'),
                    'price': subscription_data.get('price', '$0.0'),
                    'is_call_support_enabled': subscription_data.get('is_call_support_enabled', False),
                    'can_change_branding': subscription_data.get('can_change_branding', False),
                    'can_show_attachments': subscription_data.get('can_show_attachments', False),
                    'can_memorize': subscription_data.get('can_memorize', False),
                    'can_get_response_from_gpt': subscription_data.get('can_get_response_from_gpt', False),
                    'can_learn_info': subscription_data.get('can_learn_info', False),
                    'can_access_url': subscription_data.get('can_access_url', False),
                    'can_access_files': subscription_data.get('can_access_files', False),
                    'can_access_sitemap': subscription_data.get('can_access_sitemap', False),
                    'can_access_confluence': subscription_data.get('can_access_confluence', False),
                    'can_access_amazon_s3': subscription_data.get('can_access_amazon_s3', False),
                    'can_access_google_drive': subscription_data.get('can_access_google_drive', False),
                    'can_access_one_drive': subscription_data.get('can_access_one_drive', False),
                    'can_access_recrawling': subscription_data.get('can_access_recrawling', False),
                    'can_access_support_agent': subscription_data.get('can_access_support_agent', False),
                    'can_access_sales_assistant': subscription_data.get('can_access_sales_assistant', False),
                    'can_access_onboarding_guide': subscription_data.get('can_access_onboarding_guide', False),
                    'can_access_learning_coach_tutor': subscription_data.get('can_access_learning_coach_tutor', False),
                    'can_access_hr_assistant': subscription_data.get('can_access_hr_assistant', False),
                    'can_access_receptionist_front_desk_agent': subscription_data.get('can_access_receptionist_front_desk_agent', False),
                    'can_access_event_assistant': subscription_data.get('can_access_event_assistant', False),
                    'can_access_product_expert': subscription_data.get('can_access_product_expert', False),
                    'can_access_feedback_collector': subscription_data.get('can_access_feedback_collector', False),
                    'can_access_custom_persona': subscription_data.get('can_access_custom_persona', False),
                    'can_access_shared_link': subscription_data.get('can_access_shared_link', False),
                    'can_access_conversation_plateform': subscription_data.get('can_access_conversation_plateform', False),
                    'can_access_website': subscription_data.get('can_access_website', False),
                    'can_access_mobile_app': subscription_data.get('can_access_mobile_app', False),
                    'can_access_ms_team': subscription_data.get('can_access_ms_team', False),
                    'can_access_slack': subscription_data.get('can_access_slack', False),
                    'can_access_openai': subscription_data.get('can_access_openai', False),
                    'can_access_azure': subscription_data.get('can_access_azure', False),
                    'can_access_bedrock': subscription_data.get('can_access_bedrock', False),
                    'can_access_anthropic': subscription_data.get('can_access_anthropic', False),
                    'can_access_conversation': subscription_data.get('can_access_conversation', False),
                    'can_access_voice_input': subscription_data.get('can_access_voice_input', False),
                    'can_access_image_video': subscription_data.get('can_access_image_video', False),
                    'can_access_sound_notification': subscription_data.get('can_access_sound_notification', False),
                    'can_access_lead_generation': subscription_data.get('can_access_lead_generation', False),
                    'can_access_citation': subscription_data.get('can_access_citation', False),
                    'can_access_branding': subscription_data.get('can_access_branding', False),
                    'can_access_logs': subscription_data.get('can_access_logs', False),
                    'can_access_support_desk': subscription_data.get('can_access_support_desk', False),
                    'can_access_help': subscription_data.get('can_access_help', False),
                }

                plan, _ = FeatureAccess.objects.get_or_create(profile_user=profile, defaults=defaults)

                organization = Organization.objects.create(owner=profile.id, subdomain=self.slugify_org_name(org_name), name=org_name, is_active=True)

                OrganizationMember.objects.create(user=profile, organization=organization, role=OrganizationMember.OWNER, invitation_accepted=True)

                profile.created_organization = organization
                profile.save()

                SendUserEmail(
                    to_email=email,
                    email_type='super_admin:sa_add_customer',
                    username=user.first_name,
                    Extra_info={
                        'password': user_serializer.validated_data.get('password', ''),
                        'organization_name': organization.name,
                        'org_subdoamin': organization.subdomain,
                        'plan': plan.plan_name.name.title() if plan and plan.plan_name else 'Free',
                    },
                )

                return Response({'message': 'Profile created successfully', 'profile_id': profile.id}, status=status.HTTP_201_CREATED)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def patch(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            profile = get_object_or_404(Profile, pk=pk)
            serializer = ProfileSerializer(profile, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response({"msg": "Profile updated successfully"}, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def delete(self, request, pk):
        try:
            if not request.user.is_active:
                return Response({'error': 'User account is deactivated'}, status=status.HTTP_403_FORBIDDEN)

            prof = get_object_or_404(Profile, pk=pk)
            prof.is_active = False
            prof.save(update_fields=['is_active'])
            return Response({"msg": "Profile deactivated successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
