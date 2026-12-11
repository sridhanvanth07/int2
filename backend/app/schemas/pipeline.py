"""Safe API and result schemas for integrated document processing."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.documents import (
    DocumentMetadata,
    DocumentFormat,
    DocumentPageMetadata,
    DocumentType,
    ProcessingStatus,
)
from app.schemas.evidence import EvidenceReport
from app.schemas.extraction import ExtractionResult
from app.schemas.ocr import OCRDocument


OCRLanguage = Literal["en", "ta", "hi"]


class ProcessDocumentRequest(BaseModel):
    """Select an existing temporary session and OCR recognition language."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1)
    language: OCRLanguage = "en"


class DocumentSessionResponse(BaseModel):
    """Session details safe for an API response; excludes the uploaded filename."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    session_id: str
    document_type: DocumentType
    file_format: DocumentFormat
    file_size_bytes: int
    page_count: int
    pdf_metadata_available: bool | None
    processing_status: ProcessingStatus
    pages: list[DocumentPageMetadata]
    created_at: datetime
    expires_at: datetime

    @classmethod
    def from_metadata(cls, metadata: DocumentMetadata) -> "DocumentSessionResponse":
        """Project stored metadata to the public, filename-free session view."""
        return cls(
            document_id=metadata.document_id,
            session_id=metadata.session_id,
            document_type=metadata.document_type,
            file_format=metadata.file_format,
            file_size_bytes=metadata.file_size_bytes,
            page_count=metadata.page_count,
            pdf_metadata_available=metadata.pdf_metadata_available,
            processing_status=metadata.processing_status,
            pages=metadata.pages,
            created_at=metadata.created_at,
            expires_at=metadata.expires_at,
        )


class DocumentPipelineResponse(BaseModel):
    """OCR, generic extraction, and deterministic evidence for one session."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["complete", "empty"]
    session: DocumentSessionResponse
    ocr_document: OCRDocument
    extraction: ExtractionResult
    evidence_report: EvidenceReport


class APIError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str


class APIErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: APIError
