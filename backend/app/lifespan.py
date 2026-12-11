"""Compose application-scoped services and release resources at shutdown."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.services.evidence.verifier import EvidenceVerifier
from app.services.extraction.service import InformationExtractionService
from app.services.ingestion.service import DocumentIngestionService
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.ocr.service import PaddleOCRService
from app.services.ollama.client import OllamaClient
from app.services.pdf_generation.service import ReviewPDFGenerationService
from app.services.pipeline.orchestrator import DocumentProcessingPipeline
from app.services.preprocessing.pipeline import ImagePreprocessingPipeline
from app.services.review.service import InformationReviewService


@asynccontextmanager
async def application_lifespan(app: FastAPI):
    """Create reusable service instances and close the shared HTTP client."""
    store = TemporaryDocumentSessionStore()
    await store.cleanup_expired_sessions()
    ollama = OllamaClient()
    preprocessing = ImagePreprocessingPipeline(session_store=store)
    app.state.session_store = store
    app.state.document_ingestion = DocumentIngestionService(session_store=store)
    app.state.preprocessing = preprocessing
    app.state.ocr = PaddleOCRService(
        session_store=store, preprocessing_pipeline=preprocessing
    )
    app.state.extraction = InformationExtractionService(ollama)
    app.state.evidence_verifier = EvidenceVerifier()
    app.state.document_pipeline = DocumentProcessingPipeline(
        session_store=store,
        preprocessing=preprocessing,
        ocr=app.state.ocr,
        extraction=app.state.extraction,
        evidence_verifier=app.state.evidence_verifier,
    )
    app.state.information_review = InformationReviewService(
        session_store=store, pipeline=app.state.document_pipeline
    )
    app.state.review_pdf_generator = ReviewPDFGenerationService()
    try:
        yield
    finally:
        await ollama.aclose()
