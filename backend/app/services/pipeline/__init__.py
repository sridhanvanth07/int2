"""Orchestration of existing document, OCR, extraction, and evidence services."""

from app.services.pipeline.orchestrator import DocumentProcessingPipeline

__all__ = ["DocumentProcessingPipeline"]
