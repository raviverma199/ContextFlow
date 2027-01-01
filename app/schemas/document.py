import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    file_type: str
    file_size_bytes: int
    status: str
    error_message: str | None
    page_count: int | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class FailedUploadItem(BaseModel):
    filename: str
    error: str


class UploadDocumentsResponse(BaseModel):
    uploaded: list[DocumentResponse]
    failed: list[FailedUploadItem]
    total_files: int
    succeeded_count: int
    failed_count: int


class CitationHighlightResponse(BaseModel):
    document_id: str
    filename: str
    file_type: str
    chunk_id: str
    chunk_index: int
    page_number: int
    total_pages: int
    prev_page: int | None
    next_page: int | None
    page_text: str
    chunk_text: str
    chunk_start: int
    chunk_end: int
    highlight_text: str
    highlight_start: int
    highlight_end: int
    file_url: str


class DocumentPageResponse(BaseModel):
    document_id: str
    filename: str
    file_type: str
    page_number: int
    total_pages: int
    prev_page: int | None
    next_page: int | None
    page_text: str
    file_url: str
