"""Coordinate existing Phase 4–6 and Phase 2–3 services for one session."""

from app.schemas.pipeline import DocumentPipelineResponse, DocumentSessionResponse, OCRLanguage
from app.services.evidence.verifier import EvidenceVerifier
from app.services.extraction.service import InformationExtractionService
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.ocr.service import PaddleOCRService
from app.services.pipeline.exceptions import DocumentNotReadyError
from app.services.preprocessing.pipeline import ImagePreprocessingPipeline


class DocumentProcessingPipeline:
    """Process each session page, then extract and verify without storing intermediates."""

    def __init__(
        self,
        *,
        session_store: TemporaryDocumentSessionStore,
        preprocessing: ImagePreprocessingPipeline,
        ocr: PaddleOCRService,
        extraction: InformationExtractionService,
        evidence_verifier: EvidenceVerifier | None = None,
    ) -> None:
        self.session_store = session_store
        self.preprocessing = preprocessing
        self.ocr = ocr
        self.extraction = extraction
        self.evidence_verifier = evidence_verifier or EvidenceVerifier()

    async def process_session(
        self, session_id: str, *, language: OCRLanguage = "en"
    ) -> DocumentPipelineResponse:
        """Run preprocessing→OCR→generic extraction→deterministic evidence checks."""
        metadata = await self.session_store.get_session(session_id)
        if metadata.processing_status != "ready":
            raise DocumentNotReadyError("Document ingestion or rendering is not complete")

        preprocessed_pages: list[tuple[int, bytes]] = []
        for page in metadata.pages:
            if metadata.document_type == "pdf":
                processed = await self.preprocessing.preprocess_session_page(
                    session_id, page.page_number
                )
            else:
                original = await self.session_store.read_original(session_id)
                processed = self.preprocessing.preprocess(
                    original,
                    session_id=session_id,
                    page_number=page.page_number,
                )
            preprocessed_pages.append((page.page_number, processed.image_bytes))

        ocr_document = await self.ocr.recognize_preprocessed_pages(
            metadata.document_id,
            preprocessed_pages,
            language=language,
        )
        extraction_result = await self.extraction.extract_ocr_document(ocr_document)
        evidence_report = self.evidence_verifier.verify(extraction_result, ocr_document)

        return DocumentPipelineResponse(
            status="complete" if ocr_document.regions else "empty",
            session=DocumentSessionResponse.from_metadata(metadata),
            ocr_document=ocr_document,
            extraction=extraction_result,
            evidence_report=evidence_report,
        )
