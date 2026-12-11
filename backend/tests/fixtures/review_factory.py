"""Synthetic Phase 7 results for Phase 8 review tests."""

from app.schemas.evidence import EvidenceReport
from app.schemas.extraction import ExtractedField, ExtractionResult
from app.schemas.ocr import BoundingBox, OCRDocument, OCRPageInfo, OCRRegion
from app.schemas.pipeline import DocumentPipelineResponse, DocumentSessionResponse
from app.services.evidence.verifier import EvidenceVerifier


def build_pipeline_result(metadata) -> DocumentPipelineResponse:
    regions = [
        OCRRegion(
            region_id=f"page-0001-region-{index:06d}",
            text=text,
            bounding_box=BoundingBox(x_min=1, y_min=index, x_max=90, y_max=index + 1),
            confidence=0.99,
            page_number=1,
        )
        for index, text in enumerate(
            ["VECTOR-1", "Term: Alpha / Beta", "Unverified: maybe"], start=1
        )
    ]
    document = OCRDocument(
        document_id=metadata.document_id,
        pages=[OCRPageInfo(page_number=1, width=100, height=100)],
        regions=regions,
    )
    extraction = ExtractionResult(
        status="partial",
        ambiguities=["The term has multiple candidates."],
        fields=[
            ExtractedField(
                semantic_key="vector identifier",
                original_label=None,
                value="VECTOR-1",
                status="extracted",
                source_text="VECTOR-1",
                source_region_ids=[regions[0].region_id],
            ),
            ExtractedField(
                semantic_key="generic term",
                original_label="Term",
                value="Alpha",
                status="ambiguous",
                source_text="Term: Alpha / Beta",
                source_region_ids=[regions[1].region_id],
                candidates=["Alpha", "Beta"],
                ambiguity="The source contains two possible values.",
            ),
            ExtractedField(
                semantic_key="unverified reading",
                original_label="Unverified",
                value="not present in source",
                status="uncertain",
                source_text="Unverified: maybe",
                source_region_ids=[regions[2].region_id],
                ambiguity="The returned value does not match its source.",
            ),
        ],
    )
    evidence: EvidenceReport = EvidenceVerifier().verify(extraction, document)
    return DocumentPipelineResponse(
        status="complete",
        session=DocumentSessionResponse.from_metadata(metadata),
        ocr_document=document,
        extraction=extraction,
        evidence_report=evidence,
    )
