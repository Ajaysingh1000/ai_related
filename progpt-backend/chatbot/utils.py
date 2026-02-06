import traceback
import ast
import json
import re
from langchain_openai import ChatOpenAI, AzureChatOpenAI
from pydantic import BaseModel, Field
from chatbot.models import ChatConversation, ChatMessage, ChatUnanswered
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView

from rest_framework.permissions import IsAuthenticated
from django.conf import settings
from progpt_backend.celery import QueueType
from celery import shared_task
from progpt_backend.prompts import GENERATE_SUMMARY_PROMPT_TEMPLATE
from progpt_backend.llm.celery import trigger_lambda, LambdaEvent


# @shared_task(bind=True, queue=QueueType.ORCHESTRATOR.value, max_retries=0, acks_late=True)
def update_external_conversation(conversation_id, *args, **kwargs):
    try:
        print(f'Updating conversation {conversation_id} with args: {args} and kwargs: {kwargs}')
        trigger_lambda(event_type=LambdaEvent.SUMMARY_GENERATION, data_source_id=None, conversation_id=conversation_id, *args, **kwargs)

        # generate_summary = kwargs.pop('generate_summary', False)

        # conversation = ChatConversation.objects.get(id=conversation_id)

        # fields_to_update = []
        # if generate_summary:
        #     generated_response = generate_conversation_summary_title(conversation_id)
        #     if generated_response:
        #         generated_title = generated_response.get('title')
        #         generated_summary = generated_response.get('summary')
        #         generated_sentiment = generated_response.get('sentiment', None)

        #         if generated_title:
        #             conversation.conversation_name = generated_title
        #             fields_to_update.append('conversation_name')
        #         if generated_summary:
        #             conversation.summary = generated_summary
        #             fields_to_update.append('summary')
        #         if generated_sentiment:
        #             conversation.sentiment = generated_sentiment
        #             fields_to_update.append('sentiment')
        # if fields_to_update:
        #     conversation.save(update_fields=fields_to_update)
        # print(f'Conversation {conversation_id} updated successfully.')

    except ChatConversation.DoesNotExist:
        traceback.print_exc()
        raise ValueError(f"Conversation with id {conversation_id} does not exist.")
    except Exception as e:
        traceback.print_exc()
        raise e


@shared_task(bind=True, queue=QueueType.ORCHESTRATOR.value, max_retries=0, acks_late=True)
def set_conversation_summary_title(self, conversation_id):
    try:
        generated_response = generate_conversation_summary_title(conversation_id)
        title = generated_response.get('title')
        summary = generated_response.get('summary')
        sentiment = generated_response.get('sentiment', None)
        conversation = ChatConversation.objects.get(id=conversation_id)
        conversation.conversation_name = title
        conversation.summary = summary
        conversation.sentiment = sentiment
        conversation.save(update_fields=['conversation_name', 'summary', 'sentiment'])
    except Exception as e:
        print(f'Error generating summary and title: {str(e)}')


def generate_conversation_summary_title(conversation_id):
    try:
        llm = AzureChatOpenAI(
            api_key=settings.AZURE_API_KEY,
            model='gpt-4o-mini',
            azure_endpoint=settings.AZURE_ENDPOINT,
            openai_api_version="2024-08-01-preview",
        )

        # Fetch all chat messages, ordered by creation time
        all_chat_messages = ChatMessage.objects.filter(conversation_id=conversation_id).order_by('created_at')

        conversation_context = ""
        likes = 0
        dislikes = 0

        for msg in all_chat_messages:
            user_query = msg.user_message.strip() if msg.user_message else ""

            try:
                bot_message = ast.literal_eval(msg.bot_message).get('bot_message', "")
            except (ValueError, SyntaxError, AttributeError):
                bot_message = msg.bot_message or ""

            current_context = f"User query: {user_query}\nBot Response: {bot_message}\n"

            if msg.is_liked or msg.is_disliked:
                feedback = "Like" if msg.is_liked else "Dislike"
                current_context += f"User feedback: {feedback}\n"
                if msg.is_liked:
                    likes += 1
                else:
                    dislikes += 1

            conversation_context += current_context

        # Compute feedback score (-1 to +1)
        total_feedback = likes + dislikes
        feedback_score = (likes - dislikes) / total_feedback if total_feedback > 0 else 0

        # Prepare prompt with feedback score
        prompt = GENERATE_SUMMARY_PROMPT_TEMPLATE.format(conversation=conversation_context, feedback_score=feedback_score)

        # Call LLM
        llm_response = llm.invoke(prompt).content
        response = parse_llm_json(llm_response)

        # Optionally adjust final sentiment score by averaging with feedback
        llm_score = response.get('sentiment', {}).get('score', 0)
        final_score = round((llm_score + feedback_score) / 2, 2)
        response['sentiment']['score'] = final_score
        response['sentiment']['reasoning'].append(f"Adjusted with user feedback score of {feedback_score:.2f}")

        return response

    except Exception as e:
        traceback.print_exc()
        print(f'Error generating summary and title: {str(e)}')
        return None


def parse_llm_json(raw: str):
    """
    Try to load raw as JSON; if that fails, strip any ```json … ``` fences and retry.
    """
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Remove ```json and ``` wrappers (we use DOTALL so we catch newlines)
        cleaned = re.sub(r'^```json\s*', '', raw, flags=re.IGNORECASE)
        cleaned = re.sub(r'\s*```$', '', cleaned)
        # Also strip any leading/trailing whitespace
        cleaned = cleaned.strip()
        return json.loads(cleaned)
