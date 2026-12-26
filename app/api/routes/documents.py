import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.models import Document, User
from app.db.session import get_db
from app.schemas.document import (
    DocumentResponse,
    FailedUploadItem,
    UploadDocumentsResponse,
)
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
