import hashlib
import uuid
from pathlib import Path, PurePosixPath

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Document, DocumentChunk
from app.services.chunker import chunk_pages
from app.services.embeddings import EmbeddingConfigError, embed_texts
from app.services.parser import parse_file

EMBED_BATCH_SIZE = 64
READ_CHUNK_SIZE = 1024 * 1024


def _sanitize_display_name(raw_name: str | None) -> str:
    if not raw_name:
        return "untitled"
    cleaned = raw_name.replace("\\", "/")
    parts = [p for p in PurePosixPath(cleaned).parts if p not in ("", "/", ".", "..")]
    return "/".join(parts) if parts else "untitled"


def _save_upload_file(upload_file: UploadFile, user_id: uuid.UUID, display_name: str) -> tuple[Path, str, int, str]:
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    ext = Path(display_name).suffix.lower()
    stored_filename = f"{uuid.uuid4().hex}{ext}"

    user_dir = Path(settings.upload_dir) / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    file_path = user_dir / stored_filename

    sha256 = hashlib.sha256()
    total_bytes = 0

    try:
        with file_path.open("wb") as out:
            while True:
                data = upload_file.file.read(READ_CHUNK_SIZE)
                if not data:
                    break
                total_bytes += len(data)
                if total_bytes > max_bytes:
                    raise ValueError(
                        f"File exceeds the {settings.max_upload_size_mb} MB upload limit"
                    )
                sha256.update(data)
                out.write(data)

        if total_bytes == 0:
            raise ValueError("Uploaded file is empty")
    except Exception:
        if file_path.exists():
            file_path.unlink()
        raise

    return file_path, stored_filename, total_bytes, sha256.hexdigest()


def _embed_in_batches(texts: list[str]) -> list[list[float]]:
    all_vectors: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[i : i + EMBED_BATCH_SIZE]
        all_vectors.extend(embed_texts(batch))
    return all_vectors


def ingest_upload_file(db: Session, user_id: uuid.UUID, upload_file: UploadFile) -> Document:
    display_name = _sanitize_display_name(upload_file.filename)
    ext = Path(display_name).suffix.lower().lstrip(".") or "txt"

    file_path, stored_filename, file_size_bytes, file_hash = _save_upload_file(
        upload_file, user_id, display_name
    )

    document = Document(
        user_id=user_id,
        filename=display_name,
        stored_filename=stored_filename,
        file_path=str(file_path),
        file_type=ext,
        mime_type=upload_file.content_type,
        file_size_bytes=file_size_bytes,
        file_hash=file_hash,
        status="processing",
    )
    db.add(document)
    db.commit()
    db.refresh(document)

    try:
        parsed = parse_file(file_path, ext)
        chunks = chunk_pages(parsed.pages)
        if not chunks:
            raise ValueError("No text chunks could be created from this file")

        vectors = _embed_in_batches([chunk.content for chunk in chunks])

        chunk_rows = [
            DocumentChunk(
                document_id=document.id,
                user_id=user_id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                page_number=chunk.page_number,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                token_count=chunk.token_count,
                chunk_metadata={"filename": display_name, "file_type": ext},
                embedding=vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        db.add_all(chunk_rows)

        document.page_count = parsed.page_count
        document.chunk_count = len(chunk_rows)
        document.status = "ready"
        document.error_message = None
        db.commit()
        db.refresh(document)
        return document
    except EmbeddingConfigError as exc:
        db.rollback()
        document.status = "failed"
        document.error_message = str(exc)
        db.add(document)
        db.commit()
        db.refresh(document)
        raise
    except Exception as exc:
        db.rollback()
        document.status = "failed"
        document.error_message = str(exc)
        db.add(document)
        db.commit()
        db.refresh(document)
        return document


def delete_document_file(file_path: str) -> None:
    path = Path(file_path)
    if path.exists():
        path.unlink()
