"""Deterministic source-region checks for extracted values."""

from app.schemas.evidence import (
    EvidenceReference,
    EvidenceReport,
    EvidenceResult,
    FieldEvidence,
)
from app.schemas.extraction import ExtractedField, ExtractionResult
from app.schemas.ocr import OCRDocument


def normalize_evidence_text(text: str) -> str:
    """Collapse whitespace only; preserve case, punctuation, digits, and OCR spelling."""
    return " ".join(text.split())


class EvidenceVerifier:
    """Verify model citations and values against immutable OCR region text."""

    def verify(self, extraction: ExtractionResult, document: OCRDocument) -> EvidenceReport:
        """Return one independently verifiable result for each field occurrence."""
        return EvidenceReport(
            document_id=document.document_id,
            fields=[
                FieldEvidence(
                    field_index=index,
                    semantic_key=field.semantic_key,
                    result=self.verify_field(field, document),
                )
                for index, field in enumerate(extraction.fields)
            ],
        )

    def verify_field(self, field: ExtractedField, document: OCRDocument) -> EvidenceResult:
        """Check citation existence, source correspondence, and value support."""
        regions_by_id = {region.region_id: region for region in document.regions}
        issues: list[str] = []
        references: list[EvidenceReference] = []
        seen_ids: set[str] = set()
        cited_regions = []
        invalid_reference = False

        for region_id in field.source_region_ids:
            if region_id in seen_ids:
                issues.append(f"Region {region_id!r} was cited more than once.")
                continue
            seen_ids.add(region_id)
            region = regions_by_id.get(region_id)
            if region is None:
                issues.append(f"Referenced region ID {region_id!r} does not exist.")
                invalid_reference = True
                continue
            cited_regions.append(region)
            references.append(
                EvidenceReference(
                    region_id=region.region_id,
                    source_text=region.text,
                    page_number=region.page_number,
                )
            )

        if not field.source_region_ids:
            issues.append("No OCR region IDs were cited for this field.")
        if not cited_regions:
            return EvidenceResult(
                status="insufficient",
                referenced_regions=references,
                supporting_text="",
                issues=issues or ["No referenced OCR regions could be resolved."],
            )

        if invalid_reference:
            return EvidenceResult(
                status="insufficient",
                referenced_regions=references,
                supporting_text="\n".join(region.text for region in cited_regions),
                issues=issues,
            )

        supporting_text = "\n".join(region.text for region in cited_regions)
        normalized_support = normalize_evidence_text(supporting_text)
        normalized_source = normalize_evidence_text(field.source_text)
        if not normalized_source or normalized_source not in normalized_support:
            issues.append("Cited source_text does not match the referenced OCR region text.")

        if field.value is not None:
            normalized_value = normalize_evidence_text(field.value)
            if not normalized_value or normalized_value not in normalized_support:
                issues.append("Extracted value is not present in the cited OCR region text.")

        unsupported_value = field.value is not None and not normalize_evidence_text(
            field.value
        ) in normalized_support
        source_mismatch = not normalized_source or normalized_source not in normalized_support
        if unsupported_value or source_mismatch:
            return EvidenceResult(
                status="insufficient",
                referenced_regions=references,
                supporting_text=supporting_text,
                issues=issues,
            )

        candidate_values = {
            normalize_evidence_text(candidate)
            for candidate in field.candidates
            if normalize_evidence_text(candidate)
        }
        normalized_value = (
            normalize_evidence_text(field.value) if field.value is not None else None
        )
        conflicting_candidate = any(
            candidate != normalized_value for candidate in candidate_values
        )
        if (
            len(candidate_values) > 1
            or conflicting_candidate
            or field.status == "ambiguous"
        ):
            issues.append("Multiple or explicitly ambiguous interpretations were preserved.")
            for candidate in sorted(candidate_values):
                if candidate not in normalized_support:
                    issues.append(
                        "At least one candidate is an interpretation rather than a literal OCR substring."
                    )
                    break
            return EvidenceResult(
                status="ambiguous",
                referenced_regions=references,
                supporting_text=supporting_text,
                issues=issues,
            )

        if field.status == "uncertain":
            issues.append("The extraction marked the field meaning as uncertain.")
            return EvidenceResult(
                status="ambiguous",
                referenced_regions=references,
                supporting_text=supporting_text,
                issues=issues,
            )

        if field.value is None:
            issues.append("No resolved value or multiple candidates were available to verify.")
            return EvidenceResult(
                status="insufficient",
                referenced_regions=references,
                supporting_text=supporting_text,
                issues=issues,
            )

        return EvidenceResult(
            status="supported",
            referenced_regions=references,
            supporting_text=supporting_text,
            issues=issues,
        )
