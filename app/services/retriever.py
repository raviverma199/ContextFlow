import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Document, DocumentChunk


@dataclass
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    page_number: int | None
    chunk_index: int
    char_start: int | None
    char_end: int | None
    content: str
    score: float


def retrieve_chunks(
    db: Session,
    user_id: uuid.UUID,
    query_embedding: list[float],
    top_k: int | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    limit = top_k if top_k is not None else settings.top_k
    distance = DocumentChunk.embedding.cosine_distance(query_embedding).label("distance")

    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.filename,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.char_start,
            DocumentChunk.char_end,
            DocumentChunk.content,
            distance,
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(
            DocumentChunk.user_id == user_id,
            Document.user_id == user_id,
            Document.status == "ready",
            DocumentChunk.embedding.is_not(None),
        )
    )

    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))

    stmt = stmt.order_by(distance.asc()).limit(limit)

    rows = db.execute(stmt).all()
    results: list[RetrievedChunk] = []
    for row in rows:
        similarity = round(max(0.0, 1.0 - float(row.distance)), 4)
        results.append(
            RetrievedChunk(
                chunk_id=row.id,
                document_id=row.document_id,
                filename=row.filename,
                page_number=row.page_number,
                chunk_index=row.chunk_index,
                char_start=row.char_start,
                char_end=row.char_end,
                content=row.content,
                score=similarity,
            )
        )

    return results
