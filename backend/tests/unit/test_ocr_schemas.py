import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas.ocr import OCRDocument

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "ocr_documents.json").read_text(
        encoding="utf-8"
    )
)


def test_original_text_and_multiple_pages_are_preserved() -> None:
    document = OCRDocument.model_validate(FIXTURES["multi_page"])
    assert [region.text for region in document.regions] == ["Batch: B-17", "Result: stable"]
    assert [region.page_number for region in document.regions] == [1, 2]


def test_empty_ocr_document_is_valid() -> None:
    document = OCRDocument.model_validate(FIXTURES["empty"])
    assert document.regions == []


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_confidence_must_be_between_zero_and_one(confidence: float) -> None:
    data = FIXTURES["single_region"].copy()
    data["regions"] = [data["regions"][0] | {"confidence": confidence}]
    with pytest.raises(ValidationError):
        OCRDocument.model_validate(data)


def test_duplicate_region_ids_are_rejected() -> None:
    with pytest.raises(ValidationError, match="unique"):
        OCRDocument.model_validate(FIXTURES["duplicate_region_ids"])


def test_zero_area_and_negative_bounding_boxes_are_rejected() -> None:
    with pytest.raises(ValidationError, match="positive width"):
        OCRDocument.model_validate(FIXTURES["invalid_coordinates"])

    data = FIXTURES["single_region"].copy()
    data["regions"] = [
        data["regions"][0]
        | {"bounding_box": {"x_min": -1, "y_min": 0, "x_max": 10, "y_max": 10}}
    ]
    with pytest.raises(ValidationError):
        OCRDocument.model_validate(data)


def test_region_box_must_fit_declared_page() -> None:
    data = FIXTURES["single_region"].copy()
    data["regions"] = [
        data["regions"][0]
        | {
            "bounding_box": {
                "x_min": 10,
                "y_min": 20,
                "x_max": 801,
                "y_max": 55,
            }
        }
    ]
    with pytest.raises(ValidationError, match="exceeds page dimensions"):
        OCRDocument.model_validate(data)


def test_declared_pages_must_be_unique_and_referenced() -> None:
    data = FIXTURES["multi_page"].copy()
    data["pages"] = [data["pages"][0], data["pages"][0]]
    with pytest.raises(ValidationError, match="page_number values must be unique"):
        OCRDocument.model_validate(data)

    data = FIXTURES["single_region"].copy()
    data["regions"] = [data["regions"][0] | {"page_number": 2}]
    with pytest.raises(ValidationError, match="undeclared page"):
        OCRDocument.model_validate(data)
