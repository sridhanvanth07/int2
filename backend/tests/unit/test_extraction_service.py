import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.schemas.extraction import ExtractionResult
from app.schemas.ocr import OCRDocument
from app.services.extraction import (
    ExtractionInvalidJSONError,
    ExtractionValidationError,
    InformationExtractionService,
)
from app.services.ollama import OllamaClient

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "extraction"


def read_sample(filename: str) -> str:
    return (FIXTURE_DIR / filename).read_text(encoding="utf-8")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def extract_with_mock(
    source_text: str,
    output: dict[str, Any],
) -> tuple[ExtractionResult, dict[str, Any]]:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "response": json.dumps(output, ensure_ascii=False),
                "thinking": "This private reasoning is not the final answer.",
                "done": True,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        client = OllamaClient(model="qwen3:4b", http_client=transport)
        service = InformationExtractionService(client)
        return await service.extract(source_text), captured


@pytest.mark.anyio
async def test_simple_labeled_text_and_json_mode() -> None:
    source = read_sample("01_simple_label.txt")
    result, captured = await extract_with_mock(
        source,
        {
            "fields": [
                {
                    "semantic_key": "invoice identifier",
                    "original_label": "Invoice code",
                    "value": "INV-0042",
                    "status": "extracted",
                    "source_text": "Invoice code: INV-0042",
                    "candidates": [],
                    "ambiguity": None,
                }
            ],
            "status": "complete",
            "ambiguities": [],
        },
    )

    request = captured["request"]
    assert request["model"] == "qwen3:4b"
    assert request["stream"] is False
    assert request["think"] is False
    assert request["options"] == {"temperature": 0}
    assert request["format"] == ExtractionResult.model_json_schema()
    assert "Invoice code: INV-0042" in request["prompt"]
    assert "Do not assume any document category" in request["prompt"]
    assert result.fields[0].value == "INV-0042"
    assert result.status == "complete"


@pytest.mark.anyio
async def test_different_labels_can_share_a_dynamic_semantic_key() -> None:
    result, _ = await extract_with_mock(
        read_sample("02_synonymous_labels.txt"),
        {
            "fields": [
                {
                    "semantic_key": "contact phone number",
                    "original_label": "Contact phone",
                    "value": "+1 555 0100",
                    "status": "extracted",
                    "source_text": "Contact phone: +1 555 0100",
                },
                {
                    "semantic_key": "contact phone number",
                    "original_label": "Telephone number",
                    "value": "+1 555 0100",
                    "status": "extracted",
                    "source_text": "Telephone number: +1 555 0100",
                },
            ],
            "status": "complete",
        },
    )

    assert len(result.fields) == 2
    assert result.fields[0].semantic_key == result.fields[1].semantic_key
    assert [field.original_label for field in result.fields] == [
        "Contact phone",
        "Telephone number",
    ]


@pytest.mark.anyio
async def test_multiple_unrelated_fields_are_returned() -> None:
    result, _ = await extract_with_mock(
        read_sample("03_unrelated_fields.txt"),
        {
            "fields": [
                {"semantic_key": "event name", "original_label": "Event", "value": "Repair café", "status": "extracted", "source_text": "Event: Repair café"},
                {"semantic_key": "date", "original_label": "Date", "value": "12 August 2026", "status": "extracted", "source_text": "Date: 12 August 2026"},
                {"semantic_key": "location", "original_label": "Location", "value": "North Hall", "status": "extracted", "source_text": "Location: North Hall"},
            ],
            "status": "complete",
        },
    )

    assert len(result.fields) == 3
    assert {field.semantic_key for field in result.fields} == {
        "event name",
        "date",
        "location",
    }


@pytest.mark.anyio
async def test_unlabeled_information_is_supported() -> None:
    result, _ = await extract_with_mock(
        read_sample("04_unlabeled.txt"),
        {
            "fields": [
                {"semantic_key": "person name", "original_label": None, "value": "Nia Okafor", "status": "extracted", "source_text": "Nia Okafor"},
                {"semantic_key": "email address", "original_label": None, "value": "nia@example.org", "status": "extracted", "source_text": "nia@example.org"},
            ],
            "status": "complete",
        },
    )

    assert all(field.original_label is None for field in result.fields)


@pytest.mark.anyio
async def test_repeated_fields_remain_separate_occurrences() -> None:
    result, _ = await extract_with_mock(
        read_sample("05_repeated_fields.txt"),
        {
            "fields": [
                {"semantic_key": "tag", "original_label": "Tag", "value": "amber", "status": "extracted", "source_text": "Tag: amber"},
                {"semantic_key": "tag", "original_label": "Tag", "value": "cobalt", "status": "extracted", "source_text": "Tag: cobalt"},
            ],
            "status": "complete",
        },
    )

    assert [field.value for field in result.fields] == ["amber", "cobalt"]


@pytest.mark.anyio
async def test_multiple_possible_values_are_marked_ambiguous() -> None:
    result, _ = await extract_with_mock(
        read_sample("06_multiple_values.txt"),
        {
            "fields": [
                {
                    "semantic_key": "delivery time",
                    "original_label": "Delivery window",
                    "value": None,
                    "status": "ambiguous",
                    "source_text": "Delivery window: 09:00 or 14:00",
                    "candidates": ["09:00", "14:00"],
                    "ambiguity": "The source gives two possible times without choosing one.",
                }
            ],
            "status": "partial",
            "ambiguities": ["Two delivery times are listed."],
        },
    )

    assert result.status == "partial"
    assert result.fields[0].candidates == ["09:00", "14:00"]
    assert result.fields[0].value is None


@pytest.mark.anyio
async def test_ambiguous_date_preserves_original_and_alternatives() -> None:
    result, _ = await extract_with_mock(
        read_sample("07_ambiguous_date.txt"),
        {
            "fields": [
                {
                    "semantic_key": "review date",
                    "original_label": "Review date",
                    "value": None,
                    "status": "ambiguous",
                    "source_text": "Review date: 03/04/2025",
                    "candidates": ["March 4, 2025", "April 3, 2025"],
                    "ambiguity": "The source does not specify whether the date is month-first or day-first.",
                }
            ],
            "status": "partial",
            "ambiguities": ["The date format is not specified."],
        },
    )

    assert result.fields[0].source_text == "Review date: 03/04/2025"
    assert len(result.fields[0].candidates) == 2


@pytest.mark.anyio
async def test_empty_input_returns_empty_result_without_model_call() -> None:
    captured: dict[str, Any] = {}

    def handler(_: httpx.Request) -> httpx.Response:
        captured["called"] = True
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        result = await InformationExtractionService(
            OllamaClient(http_client=transport)
        ).extract(read_sample("08_empty.txt"))

    assert result.status == "empty"
    assert result.fields == []
    assert captured.get("called") is None


@pytest.mark.anyio
async def test_ocr_mistakes_are_preserved_verbatim() -> None:
    source = read_sample("09_ocr_mistakes.txt")
    result, _ = await extract_with_mock(
        source,
        {
            "fields": [
                {"semantic_key": "invoice_total", "original_label": "Invo1ce totaI", "value": "$1O8.5O", "status": "extracted", "source_text": "Invo1ce totaI: $1O8.5O", "candidates": ["Invoice total"]},
                {"semantic_key": "reference code", "original_label": "Ref", "value": "ABCl23", "status": "extracted", "source_text": "Ref: ABCl23"},
            ],
            "status": "complete",
        },
    )

    assert result.fields[0].original_label == "Invo1ce totaI"
    assert result.fields[0].value == "$1O8.5O"
    assert result.fields[0].candidates == []
    assert result.fields[1].value == "ABCl23"


@pytest.mark.anyio
async def test_unfamiliar_information_types_are_not_rejected() -> None:
    result, _ = await extract_with_mock(
        read_sample("10_unfamiliar_types.txt"),
        {
            "fields": [
                {"semantic_key": "spectral drift", "original_label": "Spectral drift", "value": "4.2 Hz", "status": "extracted", "source_text": "Spectral drift: 4.2 Hz"},
                {"semantic_key": "glyph index", "original_label": "Glyph index", "value": "K-19", "status": "extracted", "source_text": "Glyph index: K-19"},
            ],
            "status": "complete",
        },
    )

    assert [field.semantic_key for field in result.fields] == [
        "spectral drift",
        "glyph index",
    ]


@pytest.mark.anyio
async def test_model_thinking_is_not_parsed_as_the_final_answer() -> None:
    result, _ = await extract_with_mock(
        "Status: ready",
        {
            "fields": [
                {"semantic_key": "status", "original_label": "Status", "value": "ready", "status": "extracted", "source_text": "Status: ready"}
            ],
            "status": "complete",
        },
    )

    assert result.fields[0].value == "ready"
    assert all("private reasoning" not in field.value for field in result.fields if field.value)


@pytest.mark.anyio
async def test_malformed_model_json_raises_extraction_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"model": "qwen3:4b", "response": "not JSON", "done": True},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        service = InformationExtractionService(OllamaClient(http_client=transport))
        with pytest.raises(ExtractionInvalidJSONError):
            await service.extract("Some source text")


@pytest.mark.anyio
async def test_invalid_model_schema_raises_validation_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "response": json.dumps({"fields": [{"unexpected": True}], "status": "complete"}),
                "done": True,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        service = InformationExtractionService(OllamaClient(http_client=transport))
        with pytest.raises(ExtractionValidationError):
            await service.extract("Some source text")


@pytest.mark.anyio
async def test_non_verbatim_value_is_withheld_instead_of_correcting_source() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "response": json.dumps(
                    {
                        "fields": [
                            {
                                "semantic_key": "total",
                                "original_label": "Total",
                                "value": "$108.50",
                                "status": "extracted",
                                "source_text": "Total: $1O8.5O",
                            }
                        ],
                        "status": "complete",
                    }
                ),
                "done": True,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        service = InformationExtractionService(OllamaClient(http_client=transport))
        result = await service.extract("Total: $1O8.5O")

    assert result.fields[0].value is None
    assert result.fields[0].status == "uncertain"
    assert "$108.50" not in result.fields[0].candidates
    assert result.status == "partial"


@pytest.mark.anyio
async def test_ocr_extraction_includes_region_identity_and_requires_citations() -> None:
    document = OCRDocument.model_validate(
        {
            "document_id": "synthetic-doc",
            "pages": [{"page_number": 1, "width": 500, "height": 500}],
            "regions": [
                {
                    "region_id": "r-1",
                    "text": "Rotor index: R-4",
                    "bounding_box": {"x_min": 1, "y_min": 2, "x_max": 200, "y_max": 30},
                    "confidence": 0.9,
                    "page_number": 1,
                }
            ],
        }
    )
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "response": json.dumps(
                    {
                        "fields": [
                            {
                                "semantic_key": "rotor index",
                                "original_label": "Rotor index",
                                "value": "R-4",
                                "status": "extracted",
                                "source_text": "Rotor index: R-4",
                                "source_region_ids": ["r-1"],
                            }
                        ],
                        "status": "complete",
                    }
                ),
                "thinking": "not final output",
                "done": True,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        result = await InformationExtractionService(
            OllamaClient(http_client=transport)
        ).extract_ocr_document(document)

    assert result.fields[0].source_region_ids == ["r-1"]
    assert '"region_id": "r-1"' in captured["payload"]["prompt"]
    assert "Rotor index: R-4" in captured["payload"]["prompt"]


@pytest.mark.anyio
async def test_ocr_extraction_rejects_fields_without_region_citations() -> None:
    document = OCRDocument.model_validate(
        {
            "document_id": "synthetic-doc",
            "regions": [
                {
                    "region_id": "r-1",
                    "text": "Marker: blue",
                    "bounding_box": {"x_min": 1, "y_min": 2, "x_max": 100, "y_max": 30},
                    "confidence": 0.9,
                    "page_number": 1,
                }
            ],
        }
    )

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "response": json.dumps(
                    {
                        "fields": [
                            {
                                "semantic_key": "marker color",
                                "original_label": "Marker",
                                "value": "blue",
                                "status": "extracted",
                                "source_text": "Marker: blue",
                            }
                        ],
                        "status": "complete",
                    }
                ),
                "done": True,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        service = InformationExtractionService(OllamaClient(http_client=transport))
        with pytest.raises(ExtractionValidationError, match="cite at least one"):
            await service.extract_ocr_document(document)


@pytest.mark.anyio
async def test_empty_ocr_document_skips_model_call() -> None:
    document = OCRDocument(document_id="empty", regions=[], pages=[])
    captured: dict[str, bool] = {}

    def handler(_: httpx.Request) -> httpx.Response:
        captured["called"] = True
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        result = await InformationExtractionService(
            OllamaClient(http_client=transport)
        ).extract_ocr_document(document)

    assert result.status == "empty"
    assert result.fields == []
    assert captured.get("called") is None
