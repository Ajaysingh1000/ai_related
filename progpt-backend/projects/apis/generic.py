import os
import base64
import uuid

# import glob

from django.contrib.auth.models import User
from datetime import datetime, timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from super_admin.custom_permissions.super_admin_permissions import IsSuperAdminGroup
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.conf import settings
from dateutil.relativedelta import relativedelta
from rest_framework.decorators import (
    api_view,
    permission_classes,
    authentication_classes,
)
from progpt_backend.utils import get_response_messages, log_event
from progpt_backend.common_langcain_qa import generate_embeddings
from progpt_backend.llm.embeddings import delete_embeddings
from accounts.models import Profile, FeatureAccess
from rest_framework.views import APIView
from projects.serializers import (
    DataSourceSerializer,
    BulkDeleteSerializer,
    DataSourceModelSerializers,
    ProfileModelAllSerializer,
    ProfileUpdateSerializer,
)
from progpt_backend.aws import S3
from projects.models import DataSource, EventLog, Project, ProjectSetting, BucketData
from chatbot.models import ChatConversation
from projects.llm import recrawl_url_confluence, process_files
from projects.swagger import (
    get_contact_us_schema,
    post_bulk_recrawl_schema,
    post_bulk_delete_schema,
    post_recrawl_schema,
    get_profile_schema,
    patch_profile_schema,
    delete_profile_schema,
    get_feature_access_schema,
)
from projects.const import CrawlingState
from progpt_backend.llm.celery import q1_process, LambdaEvent, trigger_lambda
from progpt_backend.utils import confluence_dataChunk_creation
from progpt_backend.custom_permissions import IsMainPlatformUser

MESSAGES = get_response_messages()


s3_instance = S3()


@method_decorator(never_cache, name='dispatch')
class DashBoardView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get(self, request):
        user = request.user
        data = Profile.objects.get(user=user)
        profile_img = data.profile_image_url
        static_keyword = '/media'

        if profile_img:
            static_index = profile_img.find(static_keyword)
            if static_index != -1:
                profile_path = profile_img[static_index + len(static_keyword) :]
            else:
                profile_path = None
        else:
            profile_path = None

        profile_user = data.user
        first_name = profile_user.first_name
        last_name = profile_user.last_name
        full_name = first_name + ' ' + last_name
        name_length = len(full_name)

        if name_length > 12:
            boolean_length = True
        else:
            boolean_length = False

        heading = 'Welcome, ' + full_name
        show_modal = request.session.pop('show_modal', False)
        free_plan_pop_up_show = False
        current_date = datetime.now(timezone.utc)
        if data.plan_expiry_at and data.plan_expiry_at < current_date:
            if data.subs_name.lower() == 'free':
                free_plan_pop_up_show = True

        return Response(
            {
                'firstName': first_name,
                'profile': profile_path,
                'heading': heading,
                'date': datetime.now(),
                'email': user.email,
                'full_name': full_name,
                'boolean_length': boolean_length,
                'is_expired': data.is_plan_expired,
                'show_modal': show_modal,
                'free_plan_expired': free_plan_pop_up_show,
                'MEDIA_URL': settings.MEDIA_URL,
            },
            status=status.HTTP_200_OK,
        )


@get_contact_us_schema
@api_view(['GET'])
@permission_classes([IsAuthenticated, IsMainPlatformUser])
@authentication_classes([MainPlatformJWTAuthentication])
def contact_us(request):
    user_id = request.user.id
    try:
        plans_data = Profile.objects.get(user_id=user_id)
    except Profile.DoesNotExist:
        return Response({'detail': 'Profile not found.'}, status=status.HTTP_404_NOT_FOUND)

    subscription_name = plans_data.subscription.plan_name.name if plans_data.subscription else None
    PREMIUM_PLANS = {'premium', 'custom'}
    is_click_available = subscription_name and subscription_name.lower() in PREMIUM_PLANS

    data_output = {
        'visible': is_click_available,
        'plans_name': subscription_name if subscription_name else None,
    }
    return Response(data_output, status=status.HTTP_200_OK)


class RecrawlData(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser, IsSuperAdminGroup]

    @post_recrawl_schema
    def post(self, request):
        data = request.data
        request_user = User.objects.get(email=request.user.email)
        serializer = DataSourceModelSerializers(data=data, partial=True)
        bill_instance = None
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        data_id = data.get('id')
        data_source_type = data.get('data_source_type')
        if data_source_type != DataSource.AWS_S3:
            data_instance = DataSource.objects.get(id=data_id)
            if not data_instance.project.is_sa_agent:
                bill_instance = Profile.objects.get(id=data_instance.project.organization.owner)
            project_instance = Project.objects.get(id=uuid.UUID(str(data_instance.project)))
        else:
            bucket_instance = BucketData.objects.get(id=data_id)
            if not bucket_instance.project.is_sa_agent:
                bill_instance = Profile.objects.get(id=bucket_instance.project.organization.owner)

        if not data_instance.project.is_sa_agent:
            if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and bill_instance.subscription.plan_name.name == 'free':
                bill_instance.is_plan_expired = True
                bill_instance.save()
                return Response(
                    {
                        'message': MESSAGES['plan-expired'],
                        'unique_id': '',
                        'status': '403',
                        'error': MESSAGES['plan-expired'],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            elif bill_instance.is_plan_expired:
                return Response(
                    {
                        'message': MESSAGES['plan-expired'],
                        'unique_id': '',
                        'status': '403',
                        'toaster_msg': MESSAGES['plan-expired'],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
                return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)
        if data_source_type == DataSource.Confluence:

            # decoded_api = base64.b64decode((data_instance.confluence_api_key).encode()).decode('utf-8')
            space_key = [
                data_instance.name,
                str(data_instance.is_fetch_attachments_enabled),
            ]
            api_key = base64.b64decode(data_instance.confluence_api_key).decode('utf-8')
            config = {
                'confluence_url': data_instance.data_url,
                'username': data_instance.confluence_username,
                'api_key': api_key,
                'space_key': [space_key],
            }
            data_instance.crawled_status = 'pending'
            data_instance.times_crawled += 1
            data_instance.save()
            chunk = confluence_dataChunk_creation(
                data_src=data_instance,
                configuration=config,
                is_recrawling=True,
            )
            log_event(project=project_instance, event_type=EventLog.RECRAWLED, user=request_user, message=f'Recrawl initiated for Confluence {data_instance.data_url}', data_source=data_instance)

            trigger_lambda(
                event_type=LambdaEvent.Q2,
                data_source_id=data_instance.pk,
                chunk_id=chunk.pk,
                billing_instance_id=bill_instance.pk,
            )
            # recrawl_url_confluence.delay(
            #     input=config,
            #     user=request.user.email,
            #     data_source_id=data_instance.pk,
            #     project_id=project_instance.id,
            #     profile_id=bill_instance.pk,
            # )

        if bill_instance and bill_instance.is_plan_expired and not data_instance.project.is_sa_agent:
            return Response({'error': MESSAGES['plan-expired']})

        if data_source_type == DataSource.Uploads:
            value = data_instance.data_url
            file_path = os.path.join(settings.MEDIA_ROOT, str(value))
            base_dir = os.path.join(settings.MEDIA_ROOT, str(project_instance.id))
            if not os.path.exists(base_dir):
                os.makedirs(base_dir)
            data_instance.crawled_status = 'pending'
            data_instance.times_crawled += 1
            data_instance.save()
            file_name = data_instance.data_url.split("/")[1]
            log_event(
                project=project_instance,
                event_type=EventLog.RECRAWLED,
                user=request_user,
                data_source=data_instance,
                message=f"Recrawl initiated for File {file_name}",
            )
            # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
            trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

        if data_source_type == DataSource.WebURL:
            url = data_instance.data_url
            key = data_instance.is_fetch_attachments_enabled
            url_list = [{'url': url, 'key': str(key)}]
            data_instance.crawled_status = 'pending'
            data_instance.times_crawled += 1
            data_instance.save()
            log_event(
                project=project_instance,
                event_type=EventLog.RECRAWLED,
                data_source=data_instance,
                user=request_user,
                message=f"Recrawl initiated for URL {data_instance.data_url}",
            )
            # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
            trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

        if data_source_type == DataSource.SiteMap:
            data_instance.crawled_status = DataSource.PENDING
            data_instance.times_crawled += 1
            data_instance.save()
            log_event(
                project=project_instance,
                event_type=EventLog.RECRAWLED,
                user=request_user,
                data_source=data_instance,
                message=f"Recrawl initiated for Sitemap {data_instance.data_url}",
            )
            # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
            trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

        if data_source_type == DataSource.AWS_S3:
            all_data_sources = bucket_instance.bucket_data_sources.all()
            for data_instance in all_data_sources:
                data_instance.crawled_status = DataSource.PENDING
                data_instance.times_crawled += 1
                data_instance.save()
                log_event(
                    project=data_instance.project,
                    event_type=EventLog.RECRAWLED,
                    user=request_user,
                    data_source=data_instance,
                    message=f'Recrawl initiated {data_instance.data_url}',
                )
                # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

        return Response({'message': 'File is Recrawled'}, status=status.HTTP_200_OK)


# @api_view(['GET','POST'])
# @permission_classes([IsAuthenticated, IsMainPlatformUser])
# @authentication_classes([MainPlatformJWTAuthentication])
class BulkRecrawl(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser, IsSuperAdminGroup]

    @post_bulk_recrawl_schema
    def post(self, request):
        try:
            count = 0
            bill_instance = None
            data = request.data
            request_user = User.objects.get(email=request.user.email)
            serializer = DataSourceSerializer(data=data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            id = serializer.validated_data.get('id')
            data_id_list = serializer.validated_data.get('data_id_list')
            # user_instance = User.objects.get(email=request.user.email)
            data_source_instance = DataSource.objects.get(id=data_id_list[0])
            if not data_source_instance.project.is_sa_agent:
                bill_instance = Profile.objects.get(id=data_source_instance.project.organization.owner)
                if datetime.now(timezone.utc) > bill_instance.plan_expiry_at and bill_instance.subscription.plan_name.name == 'free':
                    bill_instance.is_plan_expired = True
                    bill_instance.save()
                    return Response(
                        {
                            'message': MESSAGES['plan-expired'],
                            'unique_id': '',
                            'status': '403',
                            'toaster_msg': MESSAGES['plan-expired'],
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                elif bill_instance.is_plan_expired:
                    return Response(
                        {
                            'message': MESSAGES['plan-expired'],
                            'unique_id': '',
                            'status': '403',
                            'toaster_msg': MESSAGES['plan-expired'],
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                elif int(bill_instance.no_of_content) >= int(bill_instance.subscription.allowed_no_of_content):
                    return Response({'error': 'You have reached the word limit of your plan. Upgrade to add more resources.'}, status=status.HTTP_400_BAD_REQUEST)

            project_instance = Project.objects.get(id=id)
            file_name_list = []
            selected_value_list = data_id_list
            for i in selected_value_list:
                data_instance = DataSource.objects.get(id=i)
                if data_instance.type == DataSource.Confluence:
                    space_key = [
                        data_instance.name,
                        str(data_instance.is_fetch_attachments_enabled),
                    ]
                    api_key = base64.b64decode(data_instance.confluence_api_key).decode('utf-8')
                    config = {
                        'confluence_url': data_instance.data_url,
                        'username': data_instance.confluence_username,
                        'api_key': api_key,
                        'space_key': [space_key],
                    }
                    to_delete = data_instance.data_url
                    # delete_embeddings(to_delete, str(data_instance.project), data_instance.id)
                    data_instance.crawled_status = 'pending'
                    data_instance.save()
                    chunk = confluence_dataChunk_creation(
                        data_src=data_instance,
                        configuration=config,
                        is_recrawling=True,
                    )
                    count += 1
                    trigger_lambda(
                        event_type=LambdaEvent.Q2,
                        data_source_id=data_instance.pk,
                        chunk_id=chunk.pk,
                        billing_instance_id=bill_instance.pk,
                    )
                    # recrawl_url_confluence.delay(
                    #     input=config,
                    #     user=request.user.email,
                    #     data_source_id=data_instance.pk,
                    #     project_id=project_instance.id,
                    #     profile_id=bill_instance.pk,
                    # )
                if bill_instance and bill_instance.is_plan_expired:
                    return Response({'error': MESSAGES['plan-expired']})

                if data_instance.type == DataSource.Uploads:
                    value = data_instance.data_url
                    file_path = os.path.join(settings.MEDIA_ROOT, str(value))
                    base_dir = os.path.join(settings.MEDIA_ROOT, str(project_instance.id))
                    if not os.path.exists(base_dir):
                        os.makedirs(base_dir)
                    data_instance.crawled_status = 'pending'
                    data_instance.save()
                    count += 1

                    # q1_process.delay(data_source_id=data_instance.pk, billing_instance=bill_instance.pk)
                    trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

                if data_instance.type == DataSource.WebURL:
                    url = data_instance.data_url
                    delete_embeddings(data_instance)
                    key = data_instance.is_fetch_attachments_enabled
                    url_list = [{'url': url, 'key': str(key)}]
                    data_instance.crawled_status = 'pending'
                    data_instance.save()
                    count += 1

                    # q1_process.delay(data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk)
                    trigger_lambda(event_type=LambdaEvent.RECRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk if bill_instance else None)

            project_instance.updated_at = datetime.now()
            project_instance.save()
            log_event(user=request_user, project=project_instance, event_type=EventLog.RECRAWLED, message=f'{count} items initiated for recrawling in bulk')

            return Response(
                {'message': MESSAGES['success.pages-recrawl-success']},
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class BulkDelete(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @post_bulk_delete_schema
    def post(self, request):
        data = request.data
        request_user = User.objects.get(email=request.user.email)
        count = 0
        serializer = BulkDeleteSerializer(data=data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        id = serializer.validated_data.get('id')
        data_id_list = serializer.validated_data.get('data_id_list')
        project_instance = Project.objects.get(id=id)
        selected_value_list = data_id_list
        try:
            data_source_count = DataSource.objects.filter(project=project_instance).count()
            is_deleting_all = len(selected_value_list) == data_source_count
            project_setting = ProjectSetting.objects.get(project=project_instance)

            has_active_features = project_setting.mobile_bot_enabled or project_setting.is_sharing_enabled or project_setting.is_embedded_enabled or project_setting.is_slack_integrated or project_setting.is_team_integrated
            if is_deleting_all and has_active_features:
                return Response(
                    {'message': MESSAGES['chatbot.cannot-delete-all-datasource']},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except ProjectSetting.DoesNotExist:
            return Response(
                {'message': MESSAGES['chatbot.agent_setting_not_found']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        for i in selected_value_list:
            data_instance = DataSource.objects.get(id=i)

            if data_instance.type == DataSource.Confluence:
                to_delete = data_instance.data_url
                delete_embeddings(data_instance)
                count += 1

            if data_instance.type in [DataSource.Uploads, DataSource.AWS_S3]:
                file_path = os.path.join(settings.MEDIA_ROOT, f'{str(id)}/{data_instance.name}')
                delete_embeddings(data_instance)
                folder_name = str(project_instance.id)
                s3_instance.delete(data_instance.name, f'projects/{folder_name}')
                if os.path.exists(file_path):
                    os.remove(file_path)
                count += 1

            if data_instance.type in (DataSource.WebURL, DataSource.SiteMap):
                url = data_instance.data_url
                delete_embeddings(data_instance)
                count += 1
            if data_instance.type == DataSource.OneDrive:
                file_path = data_instance.data_url
                delete_embeddings(data_instance)
                if os.path.exists(file_path):
                    os.remove(file_path)
                count += 1
            data_instance.delete()
        project_instance.updated_at = datetime.now()
        project_instance.save()
        log_event(user=request_user, project=project_instance, event_type=EventLog.DELETED, message=f'{count} items deleted in bulk')

        return Response(
            {'message': MESSAGES['success.pages-delete-success']},
            status=status.HTTP_200_OK,
        )


class ProfileView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @get_profile_schema
    def get(self, request):
        try:
            user = request.user
            profile_instance = Profile.objects.get(user=user)
            user_id = profile_instance.id
            profile_data = ProfileModelAllSerializer(profile_instance).data

            profile_img = profile_data.get('profile_image_url', None)

            if profile_img:
                profile_path = s3_instance.presigned_url(profile_img, 'profile', '', '')
            else:
                profile_path = ''
            current_plan_name = ''
            remaining_time_to_expire = ''
            remaining_days_to_expire = ''
            formatted_expiry = ''
            if profile_instance:
                # plan_id = profile_data.get('subscription', '')
                plan = FeatureAccess.objects.get(profile_user=profile_instance)
                current_plan_name = plan.plan_name.name

                # for expiry time
                now = datetime.now(timezone.utc)
                expiry = profile_data.get('plan_expiry_at', None)
                expiry = datetime.fromisoformat(expiry.replace('Z', '+00:00'))
                if expiry is None:
                    raise ValueError('Invalid expiry date set:The plan expiry date is not set.')
                delta = expiry - now
                remaining_days_to_expire = delta.days
                delta = relativedelta(expiry, now)
                formatted_expiry = expiry.strftime('%B %d, %Y')

                remaining_time_to_expire = {
                    'years': delta.years,
                    'months': delta.months,
                    'days': delta.days,
                    'hours': delta.hours,
                    'minutes': delta.minutes,
                    'seconds': delta.seconds,
                }

            return Response(
                {
                    'title': 'Profile',
                    'current_plan_id': plan.id if plan else '',
                    'user_id': user_id,
                    'current_plan_name': current_plan_name,
                    'remaining_time_to_expire': remaining_time_to_expire,
                    'remaining_days_to_expire': remaining_days_to_expire,
                    'formatted_expiry_date': formatted_expiry,
                    'name': user.get_full_name(),
                    'email': user.email,
                    'address': profile_data.get('address', ''),
                    'profile_img_path': profile_path,
                    'firstName': user.first_name,
                    'lastName': user.last_name,
                    'MEDIA_URL': settings.MEDIA_URL,
                    'file_extension': MESSAGES['file-extension'],
                    'profile_update_success_msg': MESSAGES.get('success.profile-updated-success'),
                    'first_name_req': MESSAGES.get('require.profile-first-name'),
                },
                status=status.HTTP_200_OK,
            )
        except Profile.DoesNotExist:
            return Response(
                {'error': 'Profile not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def delete_existing_profile_image(self, pattern):
        s3_instance.delete(pattern, 'profile')

    @patch_profile_schema
    def patch(self, request):
        try:
            user = request.user
            profile_instance = Profile.objects.get(user=user)
            profile_data = ProfileModelAllSerializer(profile_instance).data
            serializers = ProfileUpdateSerializer(data=request.data)
            if not serializers.is_valid():
                return Response(
                    {'error': serializers.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            new_profile_image = request.FILES.get('profile_image')

            new_firstname = serializers.validated_data.get('firstname', None)
            new_lastname = serializers.validated_data.get('lastname', None)
            # user_instance=User.objects.get(user=user)
            user_instance = user
            if new_firstname or new_lastname:
                if new_firstname:
                    user_instance.first_name = new_firstname
                user_instance.last_name = new_lastname if new_lastname else ''
                user_instance.save()

            # Update all ChatConversations related to this user with the new full name
            full_name = f'{user_instance.first_name} {user_instance.last_name}'.strip()
            ChatConversation.objects.filter(user_id=user_instance.id).exclude(name_show='Anonymous').update(name_show=full_name)

            updated_profile_image_url = ''
            if new_profile_image:
                image_extension = os.path.splitext(new_profile_image.name)[1].lower()
                valid_extension_list = ['.png', '.jpg', '.jpeg', '.svg', '.gif']
                if image_extension not in valid_extension_list:
                    return Response(
                        {'error': MESSAGES.get('file-extension', 'Invalid image extension')},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                filename = f'{request.user.email}{image_extension}'
                profile_img = profile_data.get('profile_image_url', None)
                if profile_img is not None:
                    self.delete_existing_profile_image(pattern=profile_img)
                else:
                    pass
                # Save the new profile image
                s3_instance.post(file=new_profile_image, filename=filename, filepath='profile', to_be_compressed=True)

                profile_instance = Profile.objects.get(user=user_instance)
                profile_instance.profile_image_url = filename
                profile_instance.save()

                updated_profile_image_url = profile_instance.profile_image_url

            return Response(
                {
                    'message': MESSAGES.get('profile.updated_success', 'success'),
                    'image': updated_profile_image_url,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @delete_profile_schema
    def delete(self, request):
        try:
            user = request.user
            profile_instance = Profile.objects.get(user=user)
            profile_data = ProfileModelAllSerializer(profile_instance).data
            profile_img = profile_data.get('profile_image_url', None)
            self.delete_existing_profile_image(pattern=profile_img)
            profile_instance = Profile.objects.get(user=request.user)
            profile_instance.profile_image_url = ''
            profile_instance.save()

            return Response({'message': 'Deleted successfully'}, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class FeatureAccessView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    @get_feature_access_schema
    def get(self, request, org_id):
        try:
            features = Profile.objects.get(created_organization=org_id)
            if not features:
                return Response({'error': 'Features for this organization not found'}, status=status.HTTP_404_NOT_FOUND)

            plan = features.subscription

            if not plan:
                return Response({'error': 'Subscription plan not found'}, status=status.HTTP_404_NOT_FOUND)

            data = {**{field.name: getattr(plan, field.name) for field in plan._meta.fields if field.name.startswith('can_')}, 'is_call_support_enabled': plan.is_call_support_enabled}

            return Response(data, status=status.HTTP_200_OK)

        except Profile.DoesNotExist:
            return Response({'error': 'Profile not found'}, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
