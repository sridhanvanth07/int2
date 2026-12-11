"""In-memory PDF generation, confirmation, Unicode, and layout tests."""

from datetime import datetime, timezone

import pymupdf
import pytest

from app.schemas.review import ReviewField, ReviewState
from app.services.pdf_generation.exceptions import PDFGenerationError, PDFNotConfirmedError
from app.services.pdf_generation.service import ReviewPDFGenerationService


def make_review(fields, *, confirmed=True):
    now = datetime.now(timezone.utc)
    return ReviewState(
        session_id="synthetic-session",
        document_id="synthetic-document",
        extraction_status="partial",
        fields=fields,
        confirmed=confirmed,
        created_at=now,
        updated_at=now,
        confirmed_at=now if confirmed else None,
    )


def field(field_id, label, value, **changes):
    attributes = {
        "field_id": field_id,
        "semantic_key": label,
        "original_label": label,
        "original_value": value,
        "current_value": value,
        "reviewed": True,
        "extraction_status": "extracted",
        "evidence_status": "supported",
    }
    attributes.update(changes)
    attributes.setdefault(
        "missing_value",
        attributes["current_value"] is None or not attributes["current_value"].strip(),
    )
    return ReviewField(**attributes)


def test_generates_valid_unicode_pdf_with_only_current_confirmed_values():
    corrected = field(
        "one", "பெயர்", "Old value", original_value="Old value",
        current_value="தமிழ் हिन्दी", value_origin="customer_correction", corrected=True,
        source_region_ids=["internal-region-42"],
    )
    empty = field("two", "Empty field", "", original_value="", current_value="")
    source_text = "Raw OCR line must never be included"
    review = make_review([corrected, empty])

    payload = ReviewPDFGenerationService().generate(review)
    with pymupdf.open(stream=payload, filetype="pdf") as document:
        extracted_text = "\n".join(page.get_text() for page in document)
        assert document.is_pdf
        assert document.page_count == 1
        assert "தமிழ்" in extracted_text and "हिन्दी" in extracted_text
        assert "Confirmed Information" in extracted_text
        assert "Old value" not in extracted_text
        assert source_text not in extracted_text
        assert "internal-region-42" not in extracted_text
        assert "Empty field" not in extracted_text


def test_long_values_flow_across_multiple_pages_without_truncation():
    long_value = ("Long synthetic value with readable words. " * 1800).strip()
    review = make_review([field("long", "Long value", long_value)])
    payload = ReviewPDFGenerationService().generate(review)
    with pymupdf.open(stream=payload, filetype="pdf") as document:
        text = "".join(page.get_text() for page in document)
        assert document.page_count > 1
        assert "Long value" in text
        assert "readable words." in text


def test_pdf_generation_rejects_unconfirmed_or_unrenderable_reviews(tmp_path):
    with pytest.raises(PDFNotConfirmedError):
        ReviewPDFGenerationService().generate(make_review([field("x", "Label", "value")], confirmed=False))
    with pytest.raises(PDFGenerationError):
        ReviewPDFGenerationService(font_path=tmp_path / "missing.ttf").generate(
            make_review([field("x", "Label", "value")])
        )
    invalid_font = tmp_path / "invalid.ttf"
    invalid_font.write_bytes(b"not a font")
    with pytest.raises(PDFGenerationError, match="configured Unicode font could not be loaded"):
        ReviewPDFGenerationService(font_path=invalid_font).generate(
            make_review([field("x", "Label", "value")])
        )


def test_pdf_generation_reports_when_no_font_has_required_glyphs():
    unsupported = field("x", "Label", "\U0010ffff")
    with pytest.raises(PDFGenerationError, match="contains every character"):
        ReviewPDFGenerationService().generate(make_review([unsupported]))


def test_pdf_validator_rejects_invalid_bytes():
    with pytest.raises(PDFGenerationError):
        ReviewPDFGenerationService._validate_pdf(b"not a pdf")
