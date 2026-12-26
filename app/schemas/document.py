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
