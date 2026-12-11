"""Orchestrate validation, safe temporary storage, PDF inspection, and rendering."""

from app.schemas.documents import DocumentMetadata, DocumentPageMetadata
from app.services.ingestion.exceptions import DocumentProcessingError
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.ingestion.validation import DocumentValidationService
from app.services.pdf_rendering.inspection import PDFInspectionService
from app.services.pdf_rendering.renderer import PDFRenderingService


class DocumentIngestionService:
    """Ingest image bytes or PDFs into expiring local sessions."""

    def __init__(
        self,
        *,
        validator: DocumentValidationService | None = None,
        session_store: TemporaryDocumentSessionStore | None = None,
        pdf_inspector: PDFInspectionService | None = None,
        pdf_renderer: PDFRenderingService | None = None,
    ) -> None:
        self.validator = validator or DocumentValidationService()
        self.session_store = session_store or TemporaryDocumentSessionStore()
        self.pdf_inspector = pdf_inspector or PDFInspectionService()
        self.pdf_renderer = pdf_renderer or PDFRenderingService()

    async def ingest(self, filename: str, source: object) -> DocumentMetadata:
        """Validate and store a document; ``source`` may be bytes or an async file object."""
        upload = await self.validator.validate(filename, source)
        inspection = None
        if upload.document_type == "pdf":
            inspection = await self.pdf_inspector.inspect(upload.content)
            pages = [
                DocumentPageMetadata(
                    page_number=page.page_number,
                    source_width=page.width_points,
                    source_height=page.height_points,
                    source_unit="points",
                )
                for page in inspection.pages
            ]
            page_count = inspection.page_count
            processing_status = "processing"
            pdf_metadata_available = inspection.metadata_available
        else:
            assert upload.image_width is not None and upload.image_height is not None
            page_count = 1
            pages = [
                DocumentPageMetadata(
                    page_number=1,
                    source_width=upload.image_width,
                    source_height=upload.image_height,
                    source_unit="pixels",
                )
            ]
            processing_status = "ready"
            pdf_metadata_available = None

        metadata = await self.session_store.create_session(
            original_content=upload.content,
            original_filename=upload.original_filename,
            document_type=upload.document_type,
            file_format=upload.file_format,
            file_size_bytes=upload.file_size_bytes,
            page_count=page_count,
            pages=pages,
            pdf_metadata_available=pdf_metadata_available,
            processing_status=processing_status,
        )

        if inspection is None:
            return metadata

        try:
            rendered_pages = await self.pdf_renderer.render(
                upload.content,
                self.session_store.rendered_pages_directory(metadata.session_id),
                inspection,
            )
            ready_metadata = metadata.model_copy(
                update={"pages": rendered_pages, "processing_status": "ready"}
            )
            await self.session_store.update_metadata(ready_metadata)
            return ready_metadata
        except Exception as exc:
            await self.session_store.delete_session(metadata.session_id)
            if isinstance(exc, DocumentProcessingError):
                raise
            raise DocumentProcessingError("The document could not be processed safely") from None
