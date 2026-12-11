import json
from pathlib import Path

import pytest

from app.schemas.extraction import ExtractedField, ExtractionResult
from app.schemas.ocr import OCRDocument
from app.services.evidence import EvidenceVerifier

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "ocr_documents.json").read_text(
        encoding="utf-8"
    )
)
VERIFIER = EvidenceVerifier()


def document(name: str) -> OCRDocument:
    return OCRDocument.model_validate(FIXTURES[name])


def field(
    *, value: str | None, source_text: str, region_ids: list[str],
    status: str = "extracted", candidates: list[str] | None = None,
    semantic_key: str = "synthetic value",
) -> ExtractedField:
    return ExtractedField(
        semantic_key=semantic_key,
        original_label=None,
        value=value,
        status=status,
        source_text=source_text,
        source_region_ids=region_ids,
        candidates=candidates or [],
    )


def test_valid_single_region_extraction_is_supported() -> None:
    result = VERIFIER.verify_field(
        field(value="R-4", source_text="Rotor index: R-4", region_ids=["r1"]),
        document("single_region"),
    )
    assert result.status == "supported"
    assert result.referenced_regions[0].source_text == "Rotor index: R-4"
    assert result.referenced_regions[0].page_number == 1


def test_multiple_regions_can_jointly_support_one_value() -> None:
    result = VERIFIER.verify_field(
        field(value="09:00", source_text="Dispatch window:\n09:00", region_ids=["label", "value"]),
        document("multi_region"),
    )
    assert result.status == "supported"
    assert [item.region_id for item in result.referenced_regions] == ["label", "value"]
    assert result.supporting_text == "Dispatch window:\n09:00"


def test_unknown_region_id_is_insufficient() -> None:
    result = VERIFIER.verify_field(
        field(value="R-4", source_text="Rotor index: R-4", region_ids=["missing"]),
        document("single_region"),
    )
    assert result.status == "insufficient"
    assert any("does not exist" in issue for issue in result.issues)


def test_value_absent_from_cited_region_is_insufficient() -> None:
    result = VERIFIER.verify_field(
        field(value="R-9", source_text="Rotor index: R-4", region_ids=["r1"]),
        document("single_region"),
    )
    assert result.status == "insufficient"
    assert any("Extracted value" in issue for issue in result.issues)


def test_cited_source_text_not_corresponding_to_region_is_insufficient() -> None:
    result = VERIFIER.verify_field(
        field(value="R-4", source_text="Rotor index: R-4 invented", region_ids=["r1"]),
        document("single_region"),
    )
    assert result.status == "insufficient"
    assert any("does not match" in issue for issue in result.issues)


def test_multiple_candidates_are_ambiguous() -> None:
    result = VERIFIER.verify_field(
        field(
            value=None,
            source_text="Allowed speed: 14 km/h or 22 km/h",
            region_ids=["options"],
            status="ambiguous",
            candidates=["14 km/h", "22 km/h"],
        ),
        document("candidates"),
    )
    assert result.status == "ambiguous"


def test_conflicting_values_from_cited_regions_are_ambiguous() -> None:
    result = VERIFIER.verify_field(
        field(
            value="open",
            source_text="Mode: open\nMode: closed",
            region_ids=["open", "closed"],
            candidates=["open", "closed"],
        ),
        document("conflicting_values"),
    )
    assert result.status == "ambiguous"
    assert "Mode: closed" in result.supporting_text


def test_ambiguous_label_value_association_is_preserved() -> None:
    result = VERIFIER.verify_field(
        field(
            value=None,
            source_text="State\neast / west",
            region_ids=["amb-label", "amb-values"],
            status="ambiguous",
            candidates=["east", "west"],
        ),
        document("ambiguous_association"),
    )
    assert result.status == "ambiguous"


def test_repeated_fields_are_verified_independently() -> None:
    extraction = ExtractionResult(
        fields=[
            field(value="amber", source_text="Tag: amber", region_ids=["tag1"], semantic_key="tag"),
            field(value="cobalt", source_text="Tag: cobalt", region_ids=["tag2"], semantic_key="tag"),
        ],
        status="complete",
    )
    report = VERIFIER.verify(extraction, document("repeated_fields"))
    assert [item.result.status for item in report.fields] == ["supported", "supported"]
    assert [item.field_index for item in report.fields] == [0, 1]


def test_empty_ocr_document_produces_empty_report() -> None:
    report = VERIFIER.verify(ExtractionResult(fields=[], status="empty"), document("empty"))
    assert report.document_id == "synthetic-empty"
    assert report.fields == []


def test_multiple_pages_keep_page_traceability() -> None:
    extraction = ExtractionResult(
        fields=[
            field(value="B-17", source_text="Batch: B-17", region_ids=["p1"]),
            field(value="stable", source_text="Result: stable", region_ids=["p2"]),
        ],
        status="complete",
    )
    report = VERIFIER.verify(extraction, document("multi_page"))
    assert [item.result.status for item in report.fields] == ["supported", "supported"]
    assert [item.result.referenced_regions[0].page_number for item in report.fields] == [1, 2]


def test_missing_region_citations_are_insufficient() -> None:
    result = VERIFIER.verify_field(
        field(value="R-4", source_text="Rotor index: R-4", region_ids=[]),
        document("single_region"),
    )
    assert result.status == "insufficient"


def test_ocr_mistake_is_only_supported_when_preserved_verbatim() -> None:
    ocr_doc = document("ocr_mistake")
    preserved = VERIFIER.verify_field(
        field(value="$1O8.5O", source_text="TotaI: $1O8.5O", region_ids=["ocr1"]),
        ocr_doc,
    )
    corrected = VERIFIER.verify_field(
        field(value="$108.50", source_text="TotaI: $1O8.5O", region_ids=["ocr1"]),
        ocr_doc,
    )
    assert preserved.status == "supported"
    assert corrected.status == "insufficient"


def test_whitespace_normalization_does_not_hide_character_changes() -> None:
    ocr_doc = document("single_region")
    whitespace_only = VERIFIER.verify_field(
        field(value="R-4", source_text="Rotor   index:\nR-4", region_ids=["r1"]),
        ocr_doc,
    )
    changed_case = VERIFIER.verify_field(
        field(value="r-4", source_text="Rotor index: R-4", region_ids=["r1"]),
        ocr_doc,
    )
    assert whitespace_only.status == "supported"
    assert changed_case.status == "insufficient"
