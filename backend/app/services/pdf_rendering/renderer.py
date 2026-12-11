"""Sequential PDF page rendering to session-local PNG files using PyMuPDF."""

import asyncio
import math
from pathlib import Path

import pymupdf

from app.core.config import settings
from app.schemas.documents import DocumentPageMetadata
from app.services.ingestion.exceptions import PDFRenderingError
from app.services.pdf_rendering.inspection import PDFInspection


class PDFRenderingService:
    """Render every page at a configured DPI without changing source content."""

    def __init__(self, dpi: int | None = None) -> None:
        self.dpi = settings.document_render_dpi if dpi is None else dpi
        self.max_page_pixels = settings.document_max_rendered_pixels
        if self.dpi <= 0:
            raise ValueError("rendering DPI must be positive")
        if self.max_page_pixels <= 0:
            raise ValueError("rendered pixel limit must be positive")

    async def render(
        self,
        content: bytes,
        output_directory: Path,
        inspection: PDFInspection,
    ) -> list[DocumentPageMetadata]:
        return await asyncio.to_thread(
            self._render_sync, content, output_directory, inspection
        )

    def _render_sync(
        self,
        content: bytes,
        output_directory: Path,
        inspection: PDFInspection,
    ) -> list[DocumentPageMetadata]:
        written_files: list[Path] = []
        try:
            output_directory.mkdir(parents=True, exist_ok=True)
            with pymupdf.open(stream=content, filetype="pdf") as pdf:
                if pdf.is_encrypted or pdf.needs_pass:
                    raise PDFRenderingError("Encrypted PDFs cannot be rendered")
                if pdf.page_count != inspection.page_count:
                    raise PDFRenderingError("PDF page count changed during processing")

                rendered_pages: list[DocumentPageMetadata] = []
                scale = self.dpi / 72
                matrix = pymupdf.Matrix(scale, scale)
                for index, source_page in enumerate(inspection.pages):
                    page_number = index + 1
                    estimated_width = math.ceil(source_page.width_points * scale)
                    estimated_height = math.ceil(source_page.height_points * scale)
                    if estimated_width * estimated_height > self.max_page_pixels:
                        raise PDFRenderingError(
                            "A PDF page exceeds the configured rendering pixel limit"
                        )
                    page = pdf.load_page(index)
                    output_path = output_directory / f"page-{page_number:04d}.png"
                    written_files.append(output_path)
                    pixmap = self._render_page(page, output_path, matrix)
                    rendered_pages.append(
                        DocumentPageMetadata(
                            page_number=page_number,
                            source_width=source_page.width_points,
                            source_height=source_page.height_points,
                            source_unit="points",
                            rendered_width_pixels=pixmap.width,
                            rendered_height_pixels=pixmap.height,
                            rendered_format="png",
                        )
                    )

                if len(rendered_pages) != inspection.page_count:
                    raise PDFRenderingError("Not every PDF page was rendered")
                return rendered_pages
        except PDFRenderingError:
            self._remove_partial_files(written_files)
            raise
        except Exception:
            self._remove_partial_files(written_files)
            raise PDFRenderingError("A PDF page could not be rendered") from None

    @staticmethod
    def _render_page(page: pymupdf.Page, output_path: Path, matrix: pymupdf.Matrix):
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        pixmap.save(output_path)
        return pixmap

    @staticmethod
    def _remove_partial_files(files: list[Path]) -> None:
        for path in files:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
