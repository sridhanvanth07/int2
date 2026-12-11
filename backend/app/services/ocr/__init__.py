"""Local PaddleOCR recognition services."""

from app.services.ocr.engine import LANGUAGE_PROFILES, PaddleOCREngineRegistry
from app.services.ocr.service import PaddleOCRService

__all__ = ["LANGUAGE_PROFILES", "PaddleOCREngineRegistry", "PaddleOCRService"]
