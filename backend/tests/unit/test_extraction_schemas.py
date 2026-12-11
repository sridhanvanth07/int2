import pytest
from pydantic import ValidationError

from app.schemas.extraction import ExtractedField, ExtractionResult


def test_schema_accepts_dynamic_semantic_keys_and_alternative_values() -> None:
    result = ExtractionResult.model_validate(
        {
            "fields": [
                {
                    "semantic_key": "unregistered scientific quantity",
                    "original_label": None,
                    "value": None,
                    "status": "ambiguous",
                    "source_text": "Flux: low or medium",
                    "candidates": ["low", "medium"],
                    "ambiguity": "Two values are present.",
                }
            ],
            "status": "partial",
            "ambiguities": ["Flux has two possible values."],
        }
    )

    assert result.fields[0].semantic_key == "unregistered scientific quantity"
    assert result.fields[0].candidates == ["low", "medium"]


def test_schema_rejects_unknown_status() -> None:
    with pytest.raises(ValidationError):
        ExtractedField.model_validate(
            {
                "semantic_key": "anything",
                "original_label": None,
                "value": "x",
                "status": "invented-status",
                "source_text": "x",
            }
        )
