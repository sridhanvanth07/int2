"""Document upload and integrated processing routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.api.dependencies import get_document_ingestion, get_document_pipeline
from app.schemas.pipeline import (
    DocumentPipelineResponse,
    DocumentSessionResponse,
    ProcessDocumentRequest,
)
from app.services.ingestion.service import DocumentIngestionService
from app.services.pipeline.orchestrator import DocumentProcessingPipeline

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post(
    "/ingest",
    response_model=DocumentSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_document(
    upload: Annotated[UploadFile, File(description="JPG, JPEG, PNG, or PDF document")],
    ingestion: Annotated[DocumentIngestionService, Depends(get_document_ingestion)],
) -> DocumentSessionResponse:
    """Validate a document and create an expiring temporary session."""
    try:
        metadata = await ingestion.ingest(upload.filename or "", upload)
    finally:
        await upload.close()
    return DocumentSessionResponse.from_metadata(metadata)


@router.post("/extract", response_model=DocumentPipelineResponse)
async def extract_document(
    request: ProcessDocumentRequest,
    pipeline: Annotated[DocumentProcessingPipeline, Depends(get_document_pipeline)],
) -> DocumentPipelineResponse:
    """Run OCR, generic extraction, and deterministic evidence checks."""
    return await pipeline.process_session(request.session_id, language=request.language)
