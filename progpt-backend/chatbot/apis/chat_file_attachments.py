from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from datetime import datetime
from projects.models import DataSource, EventLog
from accounts.models import Organization, Profile
from chatbot.models import ConversationAttachmentEmbeddings
from progpt_backend.utils import log_event
from progpt_backend.aws import S3
from progpt_backend.llm.celery import trigger_lambda, LambdaEvent
import logging
from django.conf import settings


s3_instance = S3()
logger = logging.getLogger(__name__)


@api_view(['POST'])
# @permission_classes([IsAuthenticated])
def upload_attachment_file(request, organization_id, conversation_id):
    try:
        files = request.FILES.getlist('files')
        user = request.user if request.user.is_authenticated else None
        organization = Organization.objects.get(id=organization_id)
        bill_instance = Profile.objects.select_related('subscription', 'subscription__plan_name').get(id=organization.owner)

        files_info = []
        for file in files:
            data_instance = DataSource(project=None, name=file.name, data_url='', crawled_status=DataSource.PENDING, type=DataSource.File_Attachment, updated_at=datetime.now(), created_at=datetime.now(), user=user, organization=organization)  # ← will be None if anonymous
            data_instance.save()

            file_url = f'{settings.ENVIRONMENT}/file_attachments/{conversation_id}/{data_instance.pk}/{file.name}'
            files_info.append({'file_name': str(file.name), 'ds_id': str(data_instance.pk)})

            data_instance.data_url = file_url
            data_instance.save(update_fields=['data_url'])

            log_event(
                project=None,
                event_type=EventLog.ADDED,
                user=user,
                message=f"File Attachments {file.name} has been added, {conversation_id}",
            )

            s3_instance.upload_file_to_s3(binary_file=file, filename=str(file.name), key=f'file_attachments/{conversation_id}/{data_instance.pk}')

            if bill_instance:
                trigger_lambda(event_type=LambdaEvent.CRAWLER, data_source_id=data_instance.pk, billing_instance_id=bill_instance.pk, conversation_id=conversation_id)

        return Response({'message': 'Uploaded, processing', 'files_info': files_info, 'conversation_id': conversation_id}, status=status.HTTP_201_CREATED)

    except Exception as e:
        logger.error(f"Error uploading attachment file: {e}", exc_info=True)
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['DELETE'])
# @permission_classes([IsAuthenticated])
def delete_attachment_file(request, organization_id, conversation_id, id):
    try:
        user = request.user if request.user.is_authenticated else None
        organization = Organization.objects.get(id=organization_id)

        data_instance = DataSource.objects.get(pk=id, organization=organization, type=DataSource.File_Attachment)

        log_event(
            project=None,
            event_type=EventLog.DELETED,
            user=user,
            message=f"File Attachment {data_instance.name} deleted, {conversation_id}",
        )

        ConversationAttachmentEmbeddings.objects.filter(conversation_id=conversation_id, metadata__data_source_id=id).delete()

        data_instance.delete()

        return Response({'message': 'File deleted successfully'}, status=status.HTTP_200_OK)

    except DataSource.DoesNotExist:
        return Response({'error': 'File not found'}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        logger.error(f"Error deleting attachment file: {e}", exc_info=True)
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
