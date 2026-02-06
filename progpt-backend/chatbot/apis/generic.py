import os
import json
import requests
import io
import ast
from openai import AzureOpenAI

from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView
from django.http import StreamingHttpResponse
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from django.conf import settings
from langchain_openai import OpenAIEmbeddings
from progpt_backend.common_langcain_qa import add_new_data, add_liked_embedding
from chatbot.serializers import ExtraDataSerializer, ChatMessageSerializer, SendEmbedLinkSerializer
from projects.models import Project, ProjectSetting
from chatbot.models import ChatMessage
from progpt_backend.emails import SendEmbedLink, DomainException
from django.contrib.auth.models import User
from chatbot.swagger import patch_like_response_schema, post_send_embed_link_view_schema
from progpt_backend.custom_permissions import IsMainPlatformUser
from progpt_backend.aws import S3

s3_instance = S3()


def get_tts_client():
    return AzureOpenAI(api_key=settings.AZURE_TTS_API_KEY, api_version="2025-03-01-preview", azure_endpoint=settings.AZURE_TTS_ENDPOINT)


class SaveExtraDataView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            serializer = ExtraDataSerializer(data=data)
            if serializer.is_valid():
                json_data = serializer.validated_data.get('jsonData')
                user_message = json_data.get('userMessage')
                previous_user_message = json_data.get('previousUserMessage')
                project_id = json_data.get('project_id')

                project = Project.objects.get(id=project_id)
                project_name = project.name

                if previous_user_message:
                    text = previous_user_message + ' : ' + user_message
                else:
                    text = user_message
                embedding = OpenAIEmbeddings()
                folder_path = os.path.join(settings.MEDIA_ROOT, project_id)
                if not os.path.exists(folder_path):
                    os.makedirs(folder_path)
                add_new_data(text, project_id)
                # file_name = f'{project_name}-:::-{user_message}.txt'
                # file_path = os.path.join(folder_path, file_name)

                # with open(file_path, 'w') as f:
                #     f.write(text)

                # generate_embeddings(file_path=file_path, persist_directory=project.chroma_db_path)

                return Response({'message': 'success'}, status=status.HTTP_200_OK)

            else:
                return Response(
                    {'error': serializer.errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        except json.JSONDecodeError:
            return Response(
                {'error': 'Invalid JSON format'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Project.DoesNotExist:
            return Response({'error': 'Project not found'}, status=status.HTTP_404_NOT_FOUND)

        except Exception as e:
            print(e)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class LikeMessage(APIView):
    # permission_classes = [IsAuthenticated, IsMainPlatformUser]
    # authentication_classes = [MainPlatformJWTAuthentication]

    @patch_like_response_schema
    def patch(self, request, chat_id):
        try:

            data = request.data
            chat_object = ChatMessage.objects.get(id=chat_id)

            if request.headers.get('ref', ''):
                try:
                    project_id = chat_object.conversation.project
                    if project_id:
                        project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
                        if not project_setting_instance.is_sharing_enabled:
                            return Response(
                                {'error': 'Share is disabled'},
                                status=status.HTTP_404_NOT_FOUND,
                            )
                except ProjectSetting.DoesNotExist as e:
                    return Response(
                        {'error': 'Project does not exist'},
                        status=status.HTTP_404_NOT_FOUND,
                    )

            serializer = ChatMessageSerializer(chat_object, data=data, partial=True)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            serializer.save()
            project_instance = Project.objects.get(id=str(chat_object.conversation.project))
            user_message = chat_object.user_message
            bot_message = chat_object.bot_message
            if isinstance(bot_message, dict):
                bot_message = json.dumps(bot_message)
            not_uuid = chat_object.conversation.project.id
            add_liked_embedding(user_message, not_uuid, bot_message, project_instance)
            return Response({"message": "Message Liked"}, status=status.HTTP_200_OK)
        except Exception as e:
            print(e)
            return Response({"error": "Something is wrong"}, status=status.HTTP_400_BAD_REQUEST)


import time
import asyncio
from asgiref.sync import sync_to_async
from django.views import View


class AloudMessage(View):
    async def get(self, request, message_id):
        try:
            chat_object = await sync_to_async(ChatMessage.objects.get)(id=message_id)
            bot_message = await sync_to_async(self._extract_message)(chat_object.bot_message)
            if not bot_message:
                from django.http import JsonResponse

                return JsonResponse({'error': 'No text found to convert'}, status=400)

            async def audio_stream():
                start_time = time.time()
                chunk_count = 0
                print(f"[{time.time() - start_time:.2f}s] Starting TTS stream...")

                client = get_tts_client()
                with client.audio.speech.with_streaming_response.create(model=settings.AZURE_TTS_DEPLOYMENT, voice=settings.AZURE_TTS_VOICE, input=bot_message, response_format="opus") as response:
                    for chunk in response.iter_bytes(chunk_size=40960):
                        if chunk:
                            elapsed = time.time() - start_time
                            chunk_count += 1
                            yield chunk
                            await asyncio.sleep(0)

            response = StreamingHttpResponse(audio_stream(), content_type='audio/opus')
            response['Cache-Control'] = 'no-cache'
            response['X-Accel-Buffering'] = 'no'
            return response

        except ChatMessage.DoesNotExist:
            from django.http import JsonResponse

            return JsonResponse({'error': 'Message not found'}, status=404)
        except Exception as e:
            print(f"Error in AloudMessage: {e}")
            from django.http import JsonResponse

            return JsonResponse({'error': str(e)}, status=500)

    def _extract_message(self, bot_message):
        """
        Extracts the text message from various possible formats.
        """
        try:
            if isinstance(bot_message, str):
                try:
                    # Try to parse if it's a stringified dict/list
                    parsed = ast.literal_eval(bot_message)
                    if isinstance(parsed, dict):
                        return parsed.get('text') or parsed.get('bot_message')
                    return bot_message
                except (ValueError, SyntaxError):
                    # It's just a plain string
                    return bot_message
            elif isinstance(bot_message, dict):
                return bot_message.get('text') or bot_message.get('bot_message')
        except Exception as e:
            print(f"Error parsing bot_message: {e}")
        return None  # Return None if no text could be extracted


class SendEmbedLinkView(APIView):
    permission_classes = [IsAuthenticated, IsMainPlatformUser]
    authentication_classes = [MainPlatformJWTAuthentication]

    @post_send_embed_link_view_schema
    def post(self, request):
        try:
            serializer = SendEmbedLinkSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({'error': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            to_email = serializer.validated_data.get('email')
            embed_link = serializer.validated_data.get('embed_link')
            try:
                to_user_name = User.objects.get(email=to_email)
                to_user_name = to_user_name.get_full_name()
            except Exception as e:
                to_user_name = 'User'

            sender_name = request.user.get_full_name() or 'Project Manager'
            SendEmbedLink(
                to_email=to_email,
                embed_link=embed_link,
                to_user_name=to_user_name,
                sender_name=sender_name,
            )
            return Response({'message': 'Email sent successfully'}, status=status.HTTP_200_OK)
        except DomainException as e:
            return Response(
                {'error': 'Invalid email', 'type': 'DomainException', 'error-detail': str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
