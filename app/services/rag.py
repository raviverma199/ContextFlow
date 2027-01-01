import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Conversation, Message
from app.prompts.rag_prompt import SYSTEM_PROMPT, build_user_prompt
from app.services.citations import build_citations
from app.services.embeddings import embed_query
from app.services.llm import generate_answer
from app.services.retriever import retrieve_chunks


@dataclass
class RAGResult:
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    citations: list[dict]


def get_or_create_conversation(
    db: Session,
    user_id: uuid.UUID,
    question: str,
    conversation_id: uuid.UUID | None = None,
) -> Conversation:
    if conversation_id is not None:
        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )
        if conversation is None:
            raise LookupError("Conversation not found")
        return conversation

    title = question.strip()[:60] or "New Chat"
    conversation = Conversation(user_id=user_id, title=title)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def answer_question(
    db: Session,
    user_id: uuid.UUID,
    question: str,
    conversation_id: uuid.UUID | None = None,
    document_ids: list[uuid.UUID] | None = None,
    top_k: int | None = None,
) -> RAGResult:
    conversation = get_or_create_conversation(db, user_id, question, conversation_id)

    recent_messages = list(
        db.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation.id,
                Message.user_id == user_id,
            )
            .order_by(Message.created_at.desc())
            .limit(6)
        )
    )
    recent_messages.reverse()
    chat_history = [{"role": m.role, "content": m.content} for m in recent_messages]

    user_message = Message(
        conversation_id=conversation.id,
        user_id=user_id,
        role="user",
        content=question,
        citations=[],
    )
    db.add(user_message)
    db.commit()

    query_embedding = embed_query(question)
    chunks = retrieve_chunks(
        db=db,
        user_id=user_id,
        query_embedding=query_embedding,
        top_k=top_k,
        document_ids=document_ids,
    )

    if not chunks:
        answer = "I could not find any relevant information in your uploaded documents."
        citations: list[dict] = []
    else:
        context_items = [
            {
                "label": index,
                "filename": chunk.filename,
                "page_number": chunk.page_number,
                "content": chunk.content,
            }
            for index, chunk in enumerate(chunks, start=1)
        ]
        user_prompt = build_user_prompt(
            question=question,
            context_items=context_items,
            chat_history=chat_history,
        )
        answer = generate_answer(SYSTEM_PROMPT, user_prompt)
        citations = build_citations(
            chunks=chunks,
            question_text=question,
            answer_text=answer,
        )

    assistant_message = Message(
        conversation_id=conversation.id,
        user_id=user_id,
        role="assistant",
        content=answer,
        citations=citations,
    )
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)

    if citations:
        enriched = []
        for item in citations:
            separator = "&" if "?" in item["citation_url"] else "?"
            updated = dict(item)
            updated["citation_url"] = f"{item['citation_url']}{separator}message_id={assistant_message.id}"
            enriched.append(updated)
        assistant_message.citations = enriched
        citations = enriched
        db.commit()

    return RAGResult(
        conversation_id=conversation.id,
        message_id=assistant_message.id,
        answer=answer,
        citations=citations,
    )
