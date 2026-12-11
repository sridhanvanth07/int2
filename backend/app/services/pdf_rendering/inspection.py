"""PDF validation and safe structural inspection using PyMuPDF."""

import asyncio
from dataclasses import dataclass

import pymupdf

from app.core.config import settings
from app.services.ingestion.exceptions import (
    CorruptedDocumentError,
    EncryptedPDFError,
    PDFPageLimitError,
)


@dataclass(frozen=True)
class PDFPageInfo:
    page_number: int
    width_points: float
    height_points: float


@dataclass(frozen=True)
class PDFInspection:
    page_count: int
    metadata_available: bool
    pages: tuple[PDFPageInfo, ...]


class PDFInspectionService:
    """Inspect PDF readability, encryption, page count, dimensions, and metadata presence."""

    def __init__(self, max_pages: int | None = None) -> None:
        self.max_pages = settings.document_max_pdf_pages if max_pages is None else max_pages
        if self.max_pages <= 0:
            raise ValueError("PDF page limit must be positive")

    async def inspect(self, content: bytes) -> PDFInspection:
        return await asyncio.to_thread(self._inspect_sync, content)

    def _inspect_sync(self, content: bytes) -> PDFInspection:
        try:
            with pymupdf.open(stream=content, filetype="pdf") as pdf:
                if pdf.is_encrypted or pdf.needs_pass:
                    raise EncryptedPDFError(
                        "Encrypted PDFs are not accepted for temporary processing"
                    )
                page_count = pdf.page_count
                if page_count < 1:
                    raise CorruptedDocumentError("The PDF contains no readable pages")
                if page_count > self.max_pages:
                    raise PDFPageLimitError(
                        "The PDF exceeds the configured page-count limit"
                    )

                page_info = []
                for index in range(page_count):
                    page = pdf.load_page(index)
                    rect = page.rect
                    if rect.width <= 0 or rect.height <= 0:
                        raise CorruptedDocumentError("A PDF page has invalid dimensions")
                    page_info.append(
                        PDFPageInfo(
                            page_number=index + 1,
                            width_points=float(rect.width),
                            height_points=float(rect.height),
                        )
                    )
                metadata = pdf.metadata or {}
                metadata_available = any(
                    value for key, value in metadata.items() if key != "format"
                )
                return PDFInspection(
                    page_count=page_count,
                    metadata_available=metadata_available,
                    pages=tuple(page_info),
                )
        except (EncryptedPDFError, PDFPageLimitError, CorruptedDocumentError):
            raise
        except Exception:
            raise CorruptedDocumentError("The PDF is unreadable or malformed") from None
