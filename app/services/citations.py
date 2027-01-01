import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk, Message
from app.services.retriever import RetrievedChunk

STOP_WORDS = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "being",
    "have",
    "has",
    "had",
    "do",
    "does",
    "did",
    "will",
    "would",
    "could",
    "should",
    "may",
    "might",
    "can",
    "to",
    "of",
    "in",
    "for",
    "on",
    "with",
    "at",
    "by",
    "from",
    "as",
    "into",
    "about",
    "like",
    "through",
    "after",
    "over",
    "between",
    "out",
    "against",
    "during",
    "without",
    "before",
    "under",
    "around",
    "among",
    "and",
    "or",
    "but",
    "if",
    "then",
    "else",
    "when",
    "where",
    "why",
    "how",
    "what",
    "which",
    "who",
    "whom",
    "this",
    "that",
    "these",
    "those",
    "it",
    "its",
    "you",
    "your",
    "we",
    "our",
    "they",
    "their",
    "me",
    "my",
    "i",
    "not",
    "no",
    "yes",
    "very",
    "just",
    "also",
    "only",
    "more",
    "most",
    "some",
    "any",
    "all",
    "according",
    "document",
    "documents",
    "uploaded",
    "source",
}

SENTENCE_PATTERN = re.compile(r"[^\n.!?]+(?:[.!?]+|$)")
TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
CITATION_BRACKET_PATTERN = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@dataclass
class SentenceSpan:
    text: str
    start: int
    end: int


@dataclass
class HighlightSpan:
    text: str
    start: int
    end: int


@dataclass
class ReconstructedPage:
    page_text: str
    chunk_spans: dict[uuid.UUID, tuple[int, int]]


def _tokenize_keywords(text: str) -> set[str]:
    return {
        token
        for token in TOKEN_PATTERN.findall(text.lower())
        if token not in STOP_WORDS and (len(token) > 2 or token.isdigit())
    }


def _split_sentences_with_spans(text: str) -> list[SentenceSpan]:
    spans: list[SentenceSpan] = []
    for match in SENTENCE_PATTERN.finditer(text):
        raw = match.group(0)
        stripped = raw.strip()
        if not stripped:
            continue
        leading = len(raw) - len(raw.lstrip())
        start = match.start() + leading
        end = start + len(stripped)
        spans.append(SentenceSpan(text=stripped, start=start, end=end))
    return spans


def extract_best_sentence_span(
    chunk_text: str,
    question_text: str = "",
    answer_text: str = "",
) -> HighlightSpan:
    cleaned = chunk_text.strip()
    if not cleaned:
        return HighlightSpan(text="", start=0, end=0)

    sentences = _split_sentences_with_spans(chunk_text)
    if not sentences:
        start = chunk_text.find(cleaned)
        return HighlightSpan(text=cleaned, start=max(0, start), end=max(0, start) + len(cleaned))

    question_tokens = _tokenize_keywords(question_text)
    answer_tokens = _tokenize_keywords(answer_text)
    numeric_tokens = {t for t in (question_tokens | answer_tokens) if t.isdigit()}

    if not question_tokens and not answer_tokens:
        first = sentences[0]
        return HighlightSpan(text=first.text, start=first.start, end=first.end)

    best_sentence = sentences[0]
    best_score = -1.0

    for sentence in sentences:
        sent_tokens = _tokenize_keywords(sentence.text)
        if not sent_tokens:
            continue

        answer_hits = len(sent_tokens & answer_tokens)
        question_hits = len(sent_tokens & question_tokens)
        numeric_hits = len(sent_tokens & numeric_tokens)

        score = (answer_hits * 2.0) + (question_hits * 1.0) + (numeric_hits * 1.5)
        if score > best_score:
            best_score = score
            best_sentence = sentence

    return HighlightSpan(
        text=best_sentence.text,
        start=best_sentence.start,
        end=best_sentence.end,
    )


def extract_used_labels(answer_text: str) -> set[int]:
    used: set[int] = set()
    for match in CITATION_BRACKET_PATTERN.finditer(answer_text):
        for piece in match.group(1).split(","):
            piece = piece.strip()
            if piece.isdigit():
                used.add(int(piece))
    return used


def build_citations(
    chunks: list[RetrievedChunk],
    question_text: str,
    answer_text: str,
) -> list[dict]:
    used_labels = extract_used_labels(answer_text)
    citations: list[dict] = []

    for label, chunk in enumerate(chunks, start=1):
        highlight = extract_best_sentence_span(
            chunk_text=chunk.content,
            question_text=question_text,
            answer_text=answer_text,
        )
        page_param = f"&page={chunk.page_number}" if chunk.page_number is not None else ""
        doc_id = str(chunk.document_id)
        chunk_id = str(chunk.chunk_id)

        page_highlight_start = (
            chunk.char_start + highlight.start
            if chunk.char_start is not None
            else highlight.start
        )
        page_highlight_end = (
            chunk.char_start + highlight.end
            if chunk.char_start is not None
            else highlight.end
        )

        citations.append(
            {
                "label": label,
                "document_id": doc_id,
                "chunk_id": chunk_id,
                "filename": chunk.filename,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "char_start": chunk.char_start,
                "char_end": chunk.char_end,
                "highlight_text": highlight.text,
                "highlight_start": page_highlight_start,
                "highlight_end": page_highlight_end,
                "quote": chunk.content,
                "score": chunk.score,
                "used_in_answer": label in used_labels,
                "citation_url": f"/documents/{doc_id}/citation?chunk_id={chunk_id}{page_param}",
                "file_url": f"/documents/{doc_id}/file",
            }
        )

    return citations


def reconstruct_page_text(chunks: list[DocumentChunk]) -> ReconstructedPage:
    if not chunks:
        return ReconstructedPage(page_text="", chunk_spans={})

    sorted_chunks = sorted(chunks, key=lambda c: c.chunk_index)
    parts: list[str] = []
    chunk_spans: dict[uuid.UUID, tuple[int, int]] = {}
    current_len = 0
    prev_char_end: int | None = None

    for chunk in sorted_chunks:
        text = chunk.content
        if not parts:
            parts.append(text)
            chunk_spans[chunk.id] = (0, len(text))
            current_len = len(text)
            prev_char_end = chunk.char_end
            continue

        if (
            chunk.char_start is not None
            and chunk.char_end is not None
            and prev_char_end is not None
        ):
            if chunk.char_start < prev_char_end:
                overlap = prev_char_end - chunk.char_start
                start_in_buf = max(0, current_len - overlap)
                remainder = text[overlap:] if overlap < len(text) else ""
                if remainder:
                    parts.append(remainder)
                    current_len += len(remainder)
                chunk_spans[chunk.id] = (start_in_buf, start_in_buf + len(text))
                prev_char_end = max(prev_char_end, chunk.char_end)
                continue

            parts.append("\n\n")
            current_len += 2
            start_in_buf = current_len
            parts.append(text)
            current_len += len(text)
            chunk_spans[chunk.id] = (start_in_buf, current_len)
            prev_char_end = chunk.char_end
            continue

        parts.append("\n\n")
        current_len += 2
        start_in_buf = current_len
        parts.append(text)
        current_len += len(text)
        chunk_spans[chunk.id] = (start_in_buf, current_len)
        prev_char_end = chunk.char_end

    return ReconstructedPage(page_text="".join(parts), chunk_spans=chunk_spans)


def _locate_highlight_in_page(
    page_text: str,
    chunk_start: int,
    chunk_end: int,
    chunk_text: str,
    highlight_text: str | None,
) -> HighlightSpan:
    target = (highlight_text or "").strip()
    if target:
        pos = page_text.find(target, chunk_start, min(len(page_text), chunk_end + 5))
        if pos != -1:
            return HighlightSpan(text=target, start=pos, end=pos + len(target))

        pos_anywhere = page_text.find(target)
        if pos_anywhere != -1:
            return HighlightSpan(
                text=target,
                start=pos_anywhere,
                end=pos_anywhere + len(target),
            )

    safe_start = max(0, min(chunk_start, len(page_text)))
    safe_end = max(safe_start, min(chunk_end, len(page_text)))
    return HighlightSpan(text=chunk_text, start=safe_start, end=safe_end)


def _get_page_bounds(
    db: Session,
    document: Document,
    page_number: int,
) -> tuple[int, int | None, int | None]:
    max_chunk_page = db.scalar(
        select(func.max(DocumentChunk.page_number)).where(
            DocumentChunk.document_id == document.id,
            DocumentChunk.user_id == document.user_id,
        )
    )
    total_pages = max(document.page_count or 0, max_chunk_page or 0, page_number, 1)
    prev_page = page_number - 1 if page_number > 1 else None
    next_page = page_number + 1 if page_number < total_pages else None
    return total_pages, prev_page, next_page


def get_citation_view(
    db: Session,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    chunk_id: uuid.UUID,
    page_number: int | None = None,
    message_id: uuid.UUID | None = None,
) -> dict:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
    )
    if document is None:
        raise LookupError("Document not found")

    chunk = db.scalar(
        select(DocumentChunk).where(
            DocumentChunk.id == chunk_id,
            DocumentChunk.document_id == document_id,
            DocumentChunk.user_id == user_id,
        )
    )
    if chunk is None:
        raise LookupError("Citation chunk not found")

    resolved_page = page_number if page_number is not None else (chunk.page_number or 1)

    page_chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.user_id == user_id,
                DocumentChunk.page_number == resolved_page,
            )
            .order_by(DocumentChunk.chunk_index.asc())
        )
    )
    if not page_chunks:
        page_chunks = [chunk]

    reconstructed = reconstruct_page_text(page_chunks)
    chunk_start, chunk_end = reconstructed.chunk_spans.get(
        chunk.id, (0, len(chunk.content))
    )

    highlight_text: str | None = None
    if message_id is not None:
        message = db.scalar(
            select(Message).where(
                Message.id == message_id,
                Message.user_id == user_id,
            )
        )
        if message is not None:
            for item in message.citations or []:
                if str(item.get("chunk_id")) == str(chunk.id):
                    highlight_text = item.get("highlight_text")
                    break

    if not highlight_text:
        local_highlight = extract_best_sentence_span(chunk.content)
        highlight_text = local_highlight.text

    highlight = _locate_highlight_in_page(
        page_text=reconstructed.page_text,
        chunk_start=chunk_start,
        chunk_end=chunk_end,
        chunk_text=chunk.content,
        highlight_text=highlight_text,
    )

    total_pages, prev_page, next_page = _get_page_bounds(db, document, resolved_page)

    return {
        "document_id": str(document.id),
        "filename": document.filename,
        "file_type": document.file_type,
        "chunk_id": str(chunk.id),
        "chunk_index": chunk.chunk_index,
        "page_number": resolved_page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page,
        "page_text": reconstructed.page_text,
        "chunk_text": chunk.content,
        "chunk_start": chunk_start,
        "chunk_end": chunk_end,
        "highlight_text": highlight.text,
        "highlight_start": highlight.start,
        "highlight_end": highlight.end,
        "file_url": f"/documents/{document.id}/file",
    }


def get_document_page_view(
    db: Session,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    page_number: int,
) -> dict:
    if page_number < 1:
        raise ValueError("Page number must be at least 1")

    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
    )
    if document is None:
        raise LookupError("Document not found")

    page_chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.user_id == user_id,
                DocumentChunk.page_number == page_number,
            )
            .order_by(DocumentChunk.chunk_index.asc())
        )
    )

    total_pages, prev_page, next_page = _get_page_bounds(db, document, page_number)
    if page_number > total_pages:
        raise LookupError("Page not found")

    reconstructed = reconstruct_page_text(page_chunks)

    return {
        "document_id": str(document.id),
        "filename": document.filename,
        "file_type": document.file_type,
        "page_number": page_number,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page,
        "page_text": reconstructed.page_text,
        "file_url": f"/documents/{document.id}/file",
    }
