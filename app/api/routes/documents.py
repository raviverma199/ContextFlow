import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.db.models import Document, User
from app.db.session import get_db
from app.schemas.document import (
    CitationHighlightResponse,
    DocumentPageResponse,
    DocumentResponse,
    FailedUploadItem,
    UploadDocumentsResponse,
)
from app.services.citations import get_citation_view, get_document_page_view
from app.services.embeddings import EmbeddingConfigError
from app.services.ingestion import delete_document_file, ingest_upload_file

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/upload",
    response_model=UploadDocumentsResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_documents(
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadDocumentsResponse:
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide at least one file",
        )

    uploaded: list[DocumentResponse] = []
    failed: list[FailedUploadItem] = []

    for upload_file in files:
        try:
            doc = ingest_upload_file(db=db, user_id=current_user.id, upload_file=upload_file)
            if doc.status == "ready":
                uploaded.append(DocumentResponse.model_validate(doc))
            else:
                failed.append(
                    FailedUploadItem(
                        filename=doc.filename,
                        error=doc.error_message or "Ingestion failed",
                    )
                )
        except EmbeddingConfigError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except ValueError as exc:
            failed.append(
                FailedUploadItem(
                    filename=upload_file.filename or "untitled",
                    error=str(exc),
                )
            )
        finally:
            upload_file.file.close()

    return UploadDocumentsResponse(
        uploaded=uploaded,
        failed=failed,
        total_files=len(files),
        succeeded_count=len(uploaded),
        failed_count=len(failed),
    )


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Document]:
    return list(
        db.scalars(
            select(Document)
            .where(Document.user_id == current_user.id)
            .order_by(Document.created_at.desc())
        )
    )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return document


@router.get("/{document_id}/citation", response_model=CitationHighlightResponse)
def get_citation_detail(
    document_id: uuid.UUID,
    chunk_id: uuid.UUID = Query(...),
    page: int | None = Query(default=None, ge=1),
    message_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CitationHighlightResponse:
    try:
        data = get_citation_view(
            db=db,
            user_id=current_user.id,
            document_id=document_id,
            chunk_id=chunk_id,
            page_number=page,
            message_id=message_id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return CitationHighlightResponse(**data)


@router.get("/{document_id}/pages/{page_number}", response_model=DocumentPageResponse)
def get_document_page(
    document_id: uuid.UUID,
    page_number: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentPageResponse:
    try:
        data = get_document_page_view(
            db=db,
            user_id=current_user.id,
            document_id=document_id,
            page_number=page_number,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return DocumentPageResponse(**data)


@router.get("/{document_id}/file")
def download_document_file(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    upload_root = Path(settings.upload_dir).resolve()
    file_path = Path(document.file_path).resolve()
    if not file_path.is_relative_to(upload_root) or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored file not found",
        )

    safe_name = Path(document.filename).name or document.stored_filename
    return FileResponse(
        path=str(file_path),
        media_type=document.mime_type or "application/octet-stream",
        filename=safe_name,
        content_disposition_type="inline",
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    file_path = document.file_path
    db.delete(document)
    db.commit()
    delete_document_file(file_path)
