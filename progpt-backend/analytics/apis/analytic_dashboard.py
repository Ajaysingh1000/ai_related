import os
import traceback
import re
from langchain_openai import ChatOpenAI
from rest_framework.response import Response
from progpt_backend.custom_authentication import MainPlatformJWTAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework import status
from accounts.models import Profile
from chatbot.models import ChatConversation, ChatMessage, LeadUser, ProjectLead
from chatbot.apis.chatbot import EmbedLeads
from projects.models import Project, ProjectMember, ProjectSetting
from projects.apis.billing import abbreviate_number
from datetime import datetime, date, time, timedelta
from projects.swagger import analytics_view_schema
from django.db.models.functions import TruncDay, Concat
from django.db.models import Count, Value, CharField, F, Q
from django.utils import timezone
from pydantic import BaseModel, Field
from typing import List
from projects.models import EventLog
from progpt_backend.utils import get_response_messages
from progpt_backend.custom_permissions import IsMainPlatformUser

MESSAGES = get_response_messages()


class AnalyticsView(APIView):
    authentication_classes = [MainPlatformJWTAuthentication]
    permission_classes = [IsAuthenticated, IsMainPlatformUser]

    def get_weeks_start_end_date(self, _date):
        week_start = _date - timedelta(days=_date.weekday())
        week_end = week_start + timedelta(days=6)
        return week_start.strftime('%Y-%m-%d'), week_end.strftime('%Y-%m-%d'), _date.strftime('%Y-%m-%d')

    @analytics_view_schema
    def get(self, request, project_id):
        try:
            project_instance = Project.objects.get(id=project_id)
            is_project_member = ProjectMember.objects.filter(
                project=project_instance,
                user=request.user.profile,
                role__in=[
                    ProjectMember.ORG_OWNER,
                    ProjectMember.ORG_ADMIN,
                    ProjectMember.PROJECT_ADMIN,
                ],
                invitation_accepted=True,
            ).exists()
            if not is_project_member:
                return Response({'error': MESSAGES['error.agent.access_denied']}, status=status.HTTP_403_FORBIDDEN)

            today = date.today()
            start_date, end_date, today = self.get_weeks_start_end_date(today)
            updated_board = request.query_params.get('updated_board', 'all')
            hour_step_size = request.query_params.get('step_size', 1)
            line_graph_range = request.query_params.getlist('line_graph_range[]', [today, today])
            bar_graph_range = request.query_params.getlist('bar_graph_range[]', [start_date, end_date])

            if updated_board != 'all':
                return self._handle_single_board_update(updated_board, project_id, line_graph_range, bar_graph_range, step_size=hour_step_size)

            result = self._number_data(project_id=project_id)
            result.update(
                {
                    'line_graph_data': (self._days_activity_data(project_id, line_graph_range[0], step_size=hour_step_size) if line_graph_range[0] == line_graph_range[1] else self._range_activity_data(project_id, line_graph_range[0], line_graph_range[1])),
                    'bar_graph_data': (self._days_activity_data(project_id, bar_graph_range[0], step_size=hour_step_size) if bar_graph_range[0] == bar_graph_range[1] else self._range_activity_data(project_id, bar_graph_range[0], bar_graph_range[1])),
                    'lead_collected': self._leads_user_matrix(project_id=project_id),
                    # 'feedback_score': self._feedback_data(project_id=project_id),
                    'like_and_dislike': self._like_and_dislike(project_id=project_id),
                }
            )
            return Response(
                result,
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response({'error': str(e), 'error-details': traceback.format_exc()})

    def _handle_single_board_update(self, updated_board, project_id, line_graph_range, bar_graph_range, step_size=1):
        result = {}
        if updated_board == 'line_graph':
            result = {'line_graph_data': (self._days_activity_data(project_id, line_graph_range[0], step_size=step_size) if line_graph_range[0] == line_graph_range[1] else self._range_activity_data(project_id, line_graph_range[0], line_graph_range[1]))}
        elif updated_board == 'bar_graph':
            result = {
                'bar_graph_data': (self._days_activity_data(project_id, bar_graph_range[0], step_size=step_size) if bar_graph_range[0] == bar_graph_range[1] else self._range_activity_data(project_id, bar_graph_range[0], bar_graph_range[1])),
            }
        else:
            return Response({'error': 'Invalid filter'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result, status=status.HTTP_200_OK)

    def _number_data(self, project_id):
        try:
            project_setting_instance = ProjectSetting.objects.get(project_id=project_id)
            return {
                'total_conversation': ChatConversation.objects.filter(project_id=project_id).count(),
                'total_members': ProjectMember.objects.filter(project_id=project_id, invitation_accepted=True).count(),
                'total_words_consumed': abbreviate_number(project_setting_instance.content_count),
                'is_collecting_leads': project_setting_instance.is_collecting_leads,
            }
        except Exception as e:
            raise Exception(f'Error(number data): {str(e)}')

    def _feedback_data(self, project_id):
        try:
            feedback = FeedBackAnalysis()
            feedback_score = feedback.calculate_for_project(project_id=project_id)
            total_score = sum(feedback_score.values())
            feedback_score_percentage = {key: round(value / total_score * 100, 2) if total_score else 0 for key, value in feedback_score.items()}
            return feedback_score_percentage
        except Exception as e:
            raise Exception(f'Error(feedback): {str(e)}')

    def _like_and_dislike(self, project_id):
        try:
            all_chat_messages = ChatMessage.objects.filter(conversation__project_id=project_id, conversation__is_external=True)
            like_cnt = all_chat_messages.filter(is_liked=True).count()
            dislike_cnt = all_chat_messages.filter(is_disliked=True).count()
            total = all_chat_messages.count()
            return {'like_cnt': like_cnt, 'dislike_cnt': dislike_cnt, 'neutral_cnt': total - (like_cnt + dislike_cnt), 'total': total}
        except Exception as e:
            raise Exception(f'Error(like and dislike): {str(e)}')

    def _days_activity_data(self, project_id, date_filter, step_size=1):
        try:
            req_date = date.today()
            if date_filter != 'today':
                if isinstance(date_filter, str):
                    try:
                        req_date = datetime.strptime(date_filter, '%Y-%m-%d').date()
                    except ValueError:
                        raise ValueError("Custom date must be in 'YYYY-MM-DD' format")
                else:
                    raise ValueError("Invalid filter: must be 'today', 'yesterday', or a valid date in 'YYYY-MM-DD' format")
            all_chat_messages = ChatMessage.objects.filter(conversation__project_id=project_id, created_at__date=req_date)
            peak_hours = []
            # Iterate through time intervals
            for i in range(0, 24, step_size):
                start_time = time(i, 0, 0)
                end_time = time((i + step_size) % 24, 0, 0)
                message_count = (
                    all_chat_messages.filter(created_at__time__gte=start_time, created_at__time__lt=end_time, conversation_id__isnull=False, user_id__isnull=False).annotate(pair=Concat(F('conversation_id'), Value('_'), F('user_id'), output_field=CharField())).values('pair').distinct().count()
                )
                peak_hours.append({'time': start_time.strftime('%H:%M'), 'count': message_count})

            return peak_hours
        except Exception as e:
            traceback.print_exc()
            raise Exception(f'Error(days_peak): {str(e)}')

    def _range_activity_data(self, project_id, start_date_filter, end_date_filter):
        try:
            try:
                if isinstance(start_date_filter, str) and isinstance(end_date_filter, str):
                    start_date = datetime.strptime(start_date_filter, '%Y-%m-%d').date()
                    end_date = datetime.strptime(end_date_filter, '%Y-%m-%d').date()
                else:
                    raise ValueError("Invalid filter: must be valid date strings in 'YYYY-MM-DD' format")
            except ValueError as ve:
                raise ValueError("Custom date must be in 'YYYY-MM-DD' format")

            if start_date > end_date:
                raise ValueError("Invalid filter: start date can't be greater than end date")

            day_wise_cnt = (
                ChatMessage.objects.filter(conversation__project_id=project_id, created_at__date__gte=start_date, created_at__date__lte=end_date, conversation_id__isnull=False, user_id__isnull=False)
                .annotate(pair=Concat(F('conversation_id'), Value('_'), F('user_id'), output_field=CharField()))
                .annotate(date=TruncDay('created_at'))
                .values('date')
                .annotate(count=Count('pair', distinct=True))
                .order_by('date')
            )
            count_map = {item['date'].strftime('%Y-%m-%d'): item['count'] for item in day_wise_cnt}
            print(count_map)
            result = []

            for i in range((end_date - start_date).days + 1):
                _date = str(start_date + timedelta(days=i))
                _cnt = count_map.get(_date, 0)
                # print(_date, _cnt)
                result.append({'date': _date, 'count': _cnt})

            return result

        except ValueError as ve:
            raise ValueError(f"Validation error: {str(ve)}")
        except Exception as e:
            raise Exception(f"Unexpected error: {str(e)}")

    def _leads_user_matrix(self, project_id):
        try:
            # Define all possible lead types
            LEAD_TYPES = ["Hot", "Warm", "Cold"]

            # Initialize result with zero counts for all lead types
            result = {lead_type: 0 for lead_type in LEAD_TYPES}

            # First update lead scores
            try:
                EmbedLeads.update_lead_score(project_id=project_id)
            except Exception as e:
                pass

            # Get lead type distribution
            project_leads = ProjectLead.objects.filter(project_id=project_id, lead__isnull=False).values('lead__type').annotate(count=Count('lead__type')).order_by('lead__type')  # Ensure lead exists

            # Update counts for existing lead types
            for lead in project_leads:
                if lead['lead__type'] in LEAD_TYPES:
                    result[lead['lead__type']] = lead['count']

            # Calculate total
            total = sum(result.values())

            # Add total to result
            result['total'] = total

            return result

        except Exception as e:
            raise Exception(f'Error in _leads_user_matrix: {str(e)}')


class FeedBackAnalysis:
    class SentimentAnalysisResponse(BaseModel):
        scores: List[float] = Field(..., description="List of sentiment scores for each session")

    def __init__(self):
        self.llm = ChatOpenAI(
            model_name='gpt-4o-mini',
            api_key=os.getenv('OPENAI_API_KEY'),
            temperature=0,
        )
        self.structured_llm = self.llm.with_structured_output(self.SentimentAnalysisResponse)
        self.SESSION_TIMEOUT = 2 * 60
        self.NEUTRAL_THRESHOLD = 0.2

    def calculate_for_project(self, project_id):
        try:
            all_conversation_of_project_id = ChatConversation.objects.filter(project_id=project_id).values_list('id', flat=True)
            score = {'positive': 0, 'negative': 0, 'neutral': 0}
            for conversation_id in all_conversation_of_project_id:

                cur = self.calculate_for_conversation(conversation_id)
                if cur and 'score' in cur:
                    score['positive'] += cur['score'].get('positive', 0)
                    score['negative'] += cur['score'].get('negative', 0)
                    score['neutral'] += cur['score'].get('neutral', 0)

            return score
        except Exception as e:
            print(f'Error in calculate_for_project: {str(e)}', traceback.format_exc())
            return {'positive': 0, 'negative': 0, 'neutral': 0}

    def calculate_for_conversation(self, conversation_id):
        try:
            conversation = ChatConversation.objects.get(id=conversation_id)
            chat_messages = ChatMessage.objects.filter(conversation=conversation).order_by('created_at')

            last_message = chat_messages.last()
            messages_count = chat_messages.count()

            # Check if we need to update the score
            needs_update = conversation.feedback_score_updated_at is None or (conversation.feedback_score_updated_at < last_message.created_at) or conversation.feedback_score is None

            if not needs_update:
                return {'score': conversation.feedback_score, 'count_msg': messages_count}

            # Get messages since last update
            recent_messages = chat_messages
            if conversation.feedback_score_updated_at:
                recent_messages = chat_messages.filter(created_at__gt=conversation.feedback_score_updated_at)

            # Group messages into sessions
            sessions = self._group_messages_into_sessions(recent_messages)
            if sessions:
                # Calculate new scores
                sentiment_counts = self._llm_chat_analyzer(sessions, conversation.feedback_score)

                # Update conversation with the sentiment counts
                conversation.feedback_score = sentiment_counts
                conversation.feedback_score_updated_at = timezone.now()
                conversation.save()

                return {'score': conversation.feedback_score, 'count_msg': messages_count}

        except Exception as e:
            print(f"Error calculating conversation score: {str(e)}", traceback.format_exc())
            raise

    def _group_messages_into_sessions(self, messages):
        """
        Group messages into sessions based on time difference between messages.
        Returns list of message sessions.
        """
        sessions = []
        current_session = []

        for msg in messages:
            if not current_session:
                current_session.append(msg)
            else:
                time_diff = (msg.created_at - current_session[-1].created_at).total_seconds()

                if time_diff < self.SESSION_TIMEOUT:
                    current_session.append(msg)
                else:
                    sessions.append(current_session)
                    current_session = [msg]

        if current_session:
            sessions.append(current_session)

        return sessions

    def _llm_chat_analyzer(self, sessions, previous_score):
        try:
            session_texts = []
            session_weights = []
            session_like_and_dislike_count = []

            # Aggregate chat history
            for index, session in enumerate(sessions):
                cleaned_messages = '\n'.join(self._clear_text(msg.user_message) for msg in session)
                session_like_and_dislike_count.append(
                    {
                        'like': sum(1 for msg in session if msg.is_liked),
                        'dislike': sum(1 for msg in session if msg.is_disliked),
                    }
                )
                session_texts.append(f"Session {index}:\n{cleaned_messages}\n")
                session_weights.append(len(session))

            all_sessions_text = "\n\n".join(session_texts)

            # Construct prompt
            prompt = f"""
                    You are a chat and query analyzer with access to multiple sessions of the user's chat history.
                    Your task is to analyze the sentiment and user experience with my chatbot.
                    Provide a sentiment score for each session between -1 and 1, where -1 represents the most negative experience and 1 represents the most positive.
                    Chat history:
                    {all_sessions_text}
                    Return your analysis in JSON format as a list of scores.
                    Example format: {{"scores": [0.5, -0.8, 0.9]}}
                    """

            # print(prompt)

            # Invoke LLM and extract sentiment scores
            sentiment_scores = self.structured_llm.invoke(prompt).scores
            # print(sentiment_scores)

            if len(sentiment_scores) != len(sessions):
                raise ValueError(f"Mismatch: Expected {len(sessions)} scores, got {len(sentiment_scores)}. Response: {sentiment_scores}")

            # Initialize sentiment counts
            sentiment_counts = previous_score if previous_score else {'positive': 0, 'negative': 0, 'neutral': 0}

            # Process sentiment scores
            for index, score in enumerate(sentiment_scores):
                weight = session_weights[index]
                like_count = session_like_and_dislike_count[index].get('like', 0)
                dislike_count = session_like_and_dislike_count[index].get('dislike', 0)
                if score > self.NEUTRAL_THRESHOLD:
                    sentiment_counts['positive'] += weight + like_count
                elif score < -self.NEUTRAL_THRESHOLD:
                    sentiment_counts['negative'] += weight + dislike_count
                else:
                    sentiment_counts['neutral'] += weight

            return sentiment_counts

        except Exception:
            traceback.print_exc()
            raise

    def _clear_text(self, txt_msg):
        if isinstance(txt_msg, list):
            txt_msg = '\n'.join(txt_msg)  # Join list elements into a single string

        cleaned = re.sub(r'\s+', ' ', txt_msg).strip()  # Replace one or more whitespace characters with a single space and trim

        # Remove immediate duplicate words (e.g., "hello hello" -> "hello")
        cleaned = re.sub(r'\b(\w+)\s+\1\b', r'\1', cleaned, flags=re.IGNORECASE)

        return cleaned
