from langgraph.graph import StateGraph, END
from pydantic import BaseModel
from typing import Any, Optional
from sentence_transformers import CrossEncoder
from langchain_community.vectorstores.pgvector import PGVector
from concurrent.futures import ThreadPoolExecutor, as_completed
from .common_langcain_qa import CONNECTION_STRING, embedding_object
from langchain.prompts import PromptTemplate
from langchain.chains.question_answering.chain import load_qa_chain
from chatbot.models import ChatMessage, ConversationAttachmentEmbeddings
from .prompts import COMBINED_ROUTER_PROMPT, AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY, IMAGE_INSTRUCTION
import ast
import json
from progpt_backend.performance_logger import log
from langgraph.config import get_stream_writer
from projects.models import ProjectSetting
from langGraph_workflow.nodes import orchestration_node, route_after_mcp, mcp_agent_node, human_input_node
from langchain.schema import Document
from pgvector.django import CosineDistance

_cross_encoder_instance: Optional[CrossEncoder] = None


class ChatState(BaseModel):
    query: str
    intent: Optional[str] = None
    # is_relevant: Optional[bool] = None
    answer: Optional[str] = None
    # Description: Optional[str] = None
    project_id: str
    name: str = ''
    category: Any = None
    docs: Any = None
    conversation_id: str = ''
    error: Any = None
    chat_history: Optional[str] = ''
    bot_persona: Any
    retriever: Any
    llm: Any
    next_action: str = ''
    deep_search: Optional[bool] = False


def get_chat_history(conversation_id, chat_history_limit=3):
    raw_history = []
    if conversation_id:
        # Assuming chat_history_limit is accessible (e.g., from settings or a global constant)
        chat_messages = ChatMessage.objects.filter(conversation_id=conversation_id).order_by('-created_at')[:chat_history_limit]
        raw_history = [(msg.user_message, ast.literal_eval(msg.bot_message).get('bot_message', '')) for msg in chat_messages]
        raw_history.reverse()

    formatted_history = [f"Human: {user_msg}\n Assistant: {ai_msg}" for user_msg, ai_msg in raw_history]
    chat_history_str = "\n\n".join(formatted_history) if raw_history else "No conversation history."

    return chat_history_str


def get_cross_encoder() -> CrossEncoder:
    """
    Lazy-loads and returns the CrossEncoder instance.
    """
    global _cross_encoder_instance
    if _cross_encoder_instance is None:
        _cross_encoder_instance = CrossEncoder('cross-encoder/ms-marco-TinyBERT-L-2-v2')
        print("CrossEncoder model loaded.")
    return _cross_encoder_instance


# class QueryClassification(BaseModel):
#     strategy: str = Field(..., description="The best suited strategy for handling the query.")
#     justification: str = Field(..., description="A short explanation of why this strategy was chosen.")
#     retrieval_queries: Optional[List[str]] = Field(default=None, min_items=1, max_items=5, description="A list of related or follow-up questions that provide context.")


def get_retriever(project_id, model_id):

    embedding = embedding_object(model_id=model_id)

    vector_store = PGVector(
        connection_string=CONNECTION_STRING,
        collection_name=project_id,
        embedding_function=embedding,
    )

    return vector_store.as_retriever(search_kwargs={"k": 20})


def retrieve_and_rerank_documents(state: ChatState):
    try:
        log(6, {"msg": "retrieve and rerank start"})

        writer = get_stream_writer()
        writer({"t": "p", "m": "Generating response"})  # {"type": "progress", "m": "Generating your answer"}, Using this message because it is streaming the message after the node is completed

        if state.error:
            return state

        doc_lists = []
        seen_content = set()  # metadata does not contain any unique so accesssing content, use uuid when it gets implemented in metadata

        # all_queries = getattr(state.category.get(), 'retrieval_queries', []) + [state.query]
        all_queries = state.category.get('retrieval_queries', [])
        all_queries.append(state.query)
        cross_encoder = get_cross_encoder()

        # Handle deep research case
        if state.deep_search:
            log(7, {"msg": "retrieve and rerank - deep research mode"})
            if state.project_id:
                project_settings = ProjectSetting.objects.get(project_id=state.project_id)
                embedding = embedding_object(model_id=project_settings.qa_model_id)
            else:
                embedding = embedding_object()

            query_embedding = embedding.embed_query(state.query)

            attachment_docs = ConversationAttachmentEmbeddings.objects.filter(conversation_id=state.conversation_id).order_by(CosineDistance('embedding', query_embedding))[:20]

            for att_doc in attachment_docs:
                content_hash = hash(att_doc.content[:200])
                if content_hash not in seen_content:
                    seen_content.add(content_hash)
                    doc = Document(page_content=att_doc.content, metadata=att_doc.metadata or {})
                    com = [[state.query, doc.page_content]]
                    scor = cross_encoder.predict(com)
                    doc.metadata["score"] = float(scor)
                    doc_lists.append(doc)
        else:
            # Existing flow
            MAX_WORKERS = 5
            log(7, {"msg": "retrieve and rerank offset"})
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                futures = {}
                for query in all_queries:
                    # Store the query with the future to access it later
                    futures[executor.submit(state.retriever.invoke, query)] = query

                for future in as_completed(futures):
                    query = futures[future]  # Access the query associated with this future
                    try:
                        retrieved_docs = future.result(timeout=10)  # wait for 10 seconds for each result
                        for doc in retrieved_docs:
                            content = hash(doc.page_content[:200])  # only hash the first 200 characters
                            if content not in seen_content:
                                seen_content.add(content)
                                com = [[f"{state.query}  {query}", doc.page_content]]
                                scor = cross_encoder.predict(com)
                                doc.metadata["score"] = float(scor)
                                doc_lists.append(doc)
                    except Exception as e:
                        print(f"error while retrieving doc for multiple query. \n error \n{e}")
        log(8, {"msg": "retrieve and rerank retrieval"})
        # for m in all_queries:
        #     retrieved_docs = retriever.invoke(m)
        #     for doc in retrieved_docs:
        #         if doc.page_content not in seen_content:
        #             doc_lists.append(doc)
        #             seen_content.add(doc.page_content)

        # for m in all_queries:
        #     retrieved_docs = retriever.invoke(m)
        #     doc_lists.extend(retrieved_docs)

        if len(doc_lists) <= 0:
            return state

        # Prepare input pairs for cross-encoder
        # arr = [[state.query, doc.page_content] for doc in doc_lists]

        # # Get scores from cross-encoder
        # scores = cross_encoder.predict(arr)

        # # Attach scores to documents
        # for doc, score in zip(doc_lists, scores):
        #     doc.metadata["score"] = float(score)

        # Sort documents based on scores in descending order
        # state.docs = [doc for _, doc in sorted(zip(scores, doc_lists), key=lambda x: x[0], reverse=True)][:20]
        state.docs = sorted(doc_lists, key=lambda doc: doc.metadata['score'], reverse=True)[:20]

    except Exception as e:
        state.error = f"Error in retrieve and rerank node {e}"
    log(9, {"msg": "retrieve and rerank end"})
    return state


# def query_translation(state: ChatState) -> ChatState:
#     try:
#         if state.error:
#             return state

#         prompt = QUERY_CLASSIFIER_PROMPT.format(query=state.query)

#         project_settings = ProjectSetting.objects.get(project_id=state.project_id)

#         client = chat_object(project_settings.qa_model_id, ModelDetails.objects.get(id=project_settings.qa_model_id))

#         chain = client.with_structured_output(QueryClassification)

#         response = chain.invoke(prompt)
#         state.category = response
#         print(f"\n\n category = {response}\n\n")

#     except ProjectSetting.DoesNotExist as e:
#         state.error = f"Error in translation node {str(e)}"

#     except ModelDetails.DoesNotExist:
#         state.error = f"Model details not found for model {project_settings.qa_model_id}"

#     except Exception as e:
#         state.error = f"Error in translation node {str(e)}"

#     return state


def generate_answer(state: ChatState) -> ChatState:
    try:
        log(10, {"msg": "generate answer start"})
        if state.error:
            return state

        is_image_disabled = False
        try:
            project_setting_instance = ProjectSetting.objects.filter(project_id=state.project_id).first()
            if project_setting_instance:
                is_image_disabled = project_setting_instance.is_image_video_response_enabled
        except Exception as e:
            print(f'handle,{is_image_disabled}')
            pass

        # Include image instruction when images
        prompt = PromptTemplate(template=AZURE_MODELS_CUSTOM_PERSONA_PROMPT_TEMPLATE_WITH_MEMORY, input_variables=['chat_history', 'context', 'custom_persona', 'query', 'image_instruction'])
        qa_chain = load_qa_chain(state.llm, chain_type="stuff", prompt=prompt)

        input_data = {
            "input_documents": state.docs or [],
            "question": state.query,
            "custom_persona": state.bot_persona,
            "chat_history": state.chat_history,
            "image_instruction": IMAGE_INSTRUCTION if is_image_disabled else "Do not include any images in the response. Only provide text descriptions of visual content.",
        }

        response = qa_chain.invoke(input_data)
        state.answer = response.get('output_text', '')

    except Exception as e:
        state.error = f"Error in generate answer node {str(e)}"
    log(12, {"msg": "generate answer end"})
    return state


# ✅ Intent Classifier
# def chain_for_intent(state: ChatState):
#     project_settings = ProjectSetting.objects.get(project_id=state.project_id)
#     llm = chat_object(project_settings.qa_model_id, ModelDetails.objects.get(id=project_settings.qa_model_id))
#     intent_prompt = ChatPromptTemplate.from_template(INTENT_PROMPT)
#     intent_chain = intent_prompt | llm | (lambda msg: msg.content.strip().lower())
#     return intent_chain


# def check_document_relevance(state: ChatState) -> ChatState:
#     cross_encoder = get_cross_encoder()
#     query = state.query
#     documents = state.Description.split("\n\n")
#     pairs = [(query, doc) for doc in documents]
#     scores = cross_encoder.predict(pairs)
#     threshold = 0.5
#     is_relevant = any(score >= threshold for score in scores)
#     return state.model_copy(update={"is_relevant": is_relevant})


# ✅ LangGraph Nodes
# def classify_node(state: ChatState) -> ChatState:
#     intent_chain = chain_for_intent(state)
#     intent = intent_chain.invoke({"user_input": state.query})
#     return state.model_copy(update={"intent": intent})


# def smalltalk_handler(state: ChatState) -> ChatState:
#     project_settings = ProjectSetting.objects.get(project_id=state.project_id)
#     llm = chat_object(project_settings.qa_model_id, ModelDetails.objects.get(id=project_settings.qa_model_id))
#     answer = llm.invoke(state.query).content
#     return state.model_copy(update={"answer": answer})


def query_handler_node(state: ChatState) -> ChatState:

    try:
        log(13, {"msg": "query handler start"})

        writer = get_stream_writer()
        writer({"t": "p", "m": "Searching"})  # {"type": "progress", "m": "Gathering the data related to the query"}, Using this message because it is streaming the message after the node is completed

        state.chat_history = "No conversation history"

        if state.conversation_id:
            state.chat_history = get_chat_history(state.conversation_id)

        response = state.llm.invoke(COMBINED_ROUTER_PROMPT.format(user_input=state.query, chat_history=state.chat_history))

        try:
            state.category = json.loads(response.content)
        except Exception as e:
            print("An error occurred during parsing of json data in common_langgrapgh: ", e)

            state.category = {"other": "True", "answer": "", "strategy": "", "justification": "", "retrieval_queries": []}

        if state.category.get('other', '') == "False":
            state.answer = state.category.get('answer', '')
            # log(17, {"msg": "direct answer provided"})

    except Exception as e:
        import traceback

        traceback.format_exc()
        # print(tracebacke)
        # log(20, {"msg": "query handler error - general"})
        state.error = f"Error in query handler node: {str(e)}"

    log(14, {"msg": "query handler end"})
    return state


# def no_data_handler(state: ChatState) -> ChatState:
#     answer = "sorry i don\'t have the answer"
#     return state.model_copy(update={"answer": answer})


def route_after_orchestration(state: ChatState):
    if getattr(state, "error", None):
        return "__end__"
    action = getattr(state, "next_action", "__end__")
    if action == "rag":
        return "query_handler"
    elif action == "mcp_agent":
        return "mcp_agent"
    elif action == "human_input":
        return "human_input"
    return "__end__"


def initiate_graph():
    log(15, {"msg": "graph build start"})
    graph = StateGraph(ChatState)
    # graph.set_entry_point("classify")
    # graph.set_entry_point("query_handler")
    # graph.add_node("classify", classify_node)
    # graph.add_node("smalltalk", smalltalk_handler)
    # graph.add_node("query_translation", query_translation)
    graph.add_node("query_handler", query_handler_node)
    graph.add_node("retrieve_and_rerank", retrieve_and_rerank_documents)
    graph.add_node("generate_answer", generate_answer)
    graph.add_node("orchestration", orchestration_node)
    graph.add_node("mcp_agent", mcp_agent_node)
    graph.add_node("human_input", human_input_node)
    # graph.add_node("check_relevance", check_document_relevance)
    # graph.add_node("no_data", no_data_handler)
    # graph.add_edge('query_translation', 'retrieve_and_rerank')
    graph.add_edge('retrieve_and_rerank', 'generate_answer')
    graph.set_entry_point("orchestration")

    # Edge routing
    # graph.add_conditional_edges("classify", lambda s: s.intent, {"greeting": "smalltalk", "farewell": "smalltalk", "gratitude": "smalltalk", "acknowledgment": "smalltalk", "other": "query_translation"})
    # graph.add_conditional_edges("check_relevance", lambda s: str(s.is_relevant).lower(), {"true": "query_translation", "false": "no_data"})
    graph.add_conditional_edges("orchestration", route_after_orchestration, {"query_handler": "query_handler", "mcp_agent": "mcp_agent", "__end__": END})
    graph.add_conditional_edges("query_handler", lambda s: s.category.get('other', 'True'), {"True": "retrieve_and_rerank", 'False': END})
    graph.add_conditional_edges("mcp_agent", route_after_mcp, {"human_input": "human_input", "__end__": END})
    graph.add_edge("human_input", END)

    for terminal in ["query_handler", "generate_answer", "human_input"]:
        graph.add_edge(terminal, END)
    log(16, {"msg": "graph build end"})
    return graph.compile()


graph = initiate_graph()
