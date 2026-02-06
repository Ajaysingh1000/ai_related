import ast
import asyncio
from typing import Optional
from sentence_transformers import CrossEncoder
from chatbot.models import ChatMessage
from channels.db import database_sync_to_async
from progpt_backend.performance_logger import log


_cross_encoder_instance: Optional[CrossEncoder] = None


@database_sync_to_async
def get_chat_history_sync(conversation_id, chat_history_limit=3):
    """Synchronous version of get_chat_history"""
    raw_history = []
    if conversation_id:
        try:
            chat_messages = list(ChatMessage.objects.filter(conversation_id=conversation_id).order_by('-created_at')[:chat_history_limit])
            for msg in chat_messages:
                try:
                    bot_data = ast.literal_eval(msg.bot_message) if msg.bot_message else {}
                    bot_msg = bot_data.get('bot_message', '') if isinstance(bot_data, dict) else ''
                    raw_history.append((msg.user_message, bot_msg))
                except (ValueError, SyntaxError):
                    raw_history.append((msg.user_message, ''))
            raw_history.reverse()
        except Exception as e:
            log(41, {"msg": f"Error fetching chat history: {e}"})

    formatted_history = [f"Human: {user_msg}\nAI: {ai_msg}" for user_msg, ai_msg in raw_history]
    chat_history_str = "\n\n".join(formatted_history) if raw_history else "No conversation history."

    return chat_history_str


async def get_chat_history(conversation_id, chat_history_limit=3):
    """Async wrapper that runs sync function in thread pool"""
    return await get_chat_history_sync(conversation_id, chat_history_limit)
