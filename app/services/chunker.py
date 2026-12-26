from dataclasses import dataclass

from app.core.config import settings
from app.services.parser import ParsedPage


@dataclass
class TextChunk:
    chunk_index: int
    content: str
    page_number: int | None
    char_start: int
    char_end: int
    token_count: int


def chunk_pages(
    pages: list[ParsedPage],
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[TextChunk]:
    size = chunk_size if chunk_size is not None else settings.chunk_size
    overlap = chunk_overlap if chunk_overlap is not None else settings.chunk_overlap

    if size <= 0:
        raise ValueError("chunk_size must be greater than 0")
    if overlap < 0 or overlap >= size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")

    chunks: list[TextChunk] = []
    chunk_index = 0

    for page in pages:
        text = page.text.strip()
        if not text:
            continue

        start = 0
        text_len = len(text)

        while start < text_len:
            raw_end = min(start + size, text_len)
            end = _find_split_point(text, start, raw_end) if raw_end < text_len else raw_end

            piece = text[start:end].strip()
            if piece:
                piece_offset = text.find(piece, start, end)
                actual_start = piece_offset if piece_offset != -1 else start
                actual_end = actual_start + len(piece)

                chunks.append(
                    TextChunk(
                        chunk_index=chunk_index,
                        content=piece,
                        page_number=page.page_number,
                        char_start=actual_start,
                        char_end=actual_end,
                        token_count=max(1, len(piece.split())),
                    )
                )
                chunk_index += 1

            if end >= text_len:
                break

            next_start = max(end - overlap, start + 1)
            start = next_start

    return chunks


def _find_split_point(text: str, start: int, end: int) -> int:
    min_pos = start + int((end - start) * 0.5)
    for separator in ("\n\n", "\n", ". ", " "):
        idx = text.rfind(separator, min_pos, end)
        if idx != -1:
            return idx + len(separator)
    return end
