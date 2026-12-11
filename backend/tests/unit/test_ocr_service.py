from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from app.services.ingestion.service import DocumentIngestionService
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.ocr.engine import LANGUAGE_PROFILES, PaddleOCREngineRegistry
from app.services.ocr.exceptions import (
    OCRInferenceError,
    OCRInitializationError,
    OCRInvalidOutputError,
)
from app.services.ocr.service import PaddleOCRService
from tests.fixtures.document_factory import make_image, make_pdf


class FakeEngine:
    def __init__(self, results: list[Any] | None = None) -> None:
        self.results = deque(results or [])
        self.calls = 0

    def predict(self, image: np.ndarray) -> Any:
        assert isinstance(image, np.ndarray)
        self.calls += 1
        return self.results.popleft()


def _paddle_result(
    texts: list[str],
    scores: list[float] | None = None,
    boxes: list[list[int]] | None = None,
) -> list[dict[str, Any]]:
    count = len(texts)
    return [
        {
            "rec_texts": texts,
            "rec_scores": scores if scores is not None else [0.9] * count,
            "rec_boxes": boxes if boxes is not None else [[5, 5, 95, 30]] * count,
        }
    ]


def test_engine_registry_initializes_once_per_language_and_uses_distinct_models() -> None:
    calls = []
    registry = PaddleOCREngineRegistry(lambda profile: calls.append(profile) or object())
    first = registry.get("en")
    second = registry.get("en")
    tamil = registry.get("ta")
    hindi = registry.get("hi")
    assert first is second
    assert len(calls) == 3
    assert LANGUAGE_PROFILES["ta"].recognizer_model == "ta_PP-OCRv5_mobile_rec"
    assert LANGUAGE_PROFILES["hi"].recognizer_model == "devanagari_PP-OCRv5_mobile_rec"
    assert tamil is not hindi


def test_engine_registry_surfaces_initialization_failure_without_caching_failure() -> None:
    def fail(_profile):
        raise RuntimeError("local model path and unrelated details")

    registry = PaddleOCREngineRegistry(fail)
    with pytest.raises(OCRInitializationError, match="could not initialize"):
        registry.get("en")
    assert registry._engines == {}


@pytest.mark.anyio
async def test_success_preserves_exact_text_boxes_and_low_confidence_regions() -> None:
    engine = FakeEngine(
        [_paddle_result(["  Name: Asha  ", "OCR? 0/1"], [0.99, 0.01], [[4, 3, 100, 28], [5, 40, 80, 68]])]
    )
    service = PaddleOCRService(engine_registry=PaddleOCREngineRegistry(lambda _profile: engine))
    document = await service.recognize_preprocessed_image(
        make_image("PNG", (120, 80)), document_id="synthetic", language="en"
    )
    assert [region.text for region in document.regions] == ["  Name: Asha  ", "OCR? 0/1"]
    assert [region.confidence for region in document.regions] == [0.99, 0.01]
    assert document.regions[0].bounding_box.model_dump() == {
        "x_min": 4.0,
        "y_min": 3.0,
        "x_max": 100.0,
        "y_max": 28.0,
    }
    assert document.regions[0].region_id == "page-0001-region-000001"
    assert len(document.lines) == 2


@pytest.mark.anyio
async def test_empty_page_is_preserved_with_page_metadata() -> None:
    engine = FakeEngine([_paddle_result([])])
    service = PaddleOCRService(engine_registry=PaddleOCREngineRegistry(lambda _profile: engine))
    document = await service.recognize_preprocessed_image(
        make_image("JPEG", (100, 60)), page_number=4, language="ta"
    )
    assert document.pages[0].page_number == 4
    assert (document.pages[0].width, document.pages[0].height) == (100, 60)
    assert document.regions == []
    assert document.lines == []
    assert document.blocks == []


@pytest.mark.anyio
async def test_invalid_paddle_output_and_inference_failures_are_not_silenced() -> None:
    malformed = FakeEngine([{"rec_texts": ["one"], "rec_scores": [0.8]}])
    service = PaddleOCRService(engine_registry=PaddleOCREngineRegistry(lambda _profile: malformed))
    with pytest.raises(OCRInvalidOutputError, match="missing recognized boxes"):
        await service.recognize_preprocessed_image(make_image("PNG"))

    class FailingEngine:
        def predict(self, _image):
            raise RuntimeError("private model internals")

    service = PaddleOCRService(
        engine_registry=PaddleOCREngineRegistry(lambda _profile: FailingEngine())
    )
    with pytest.raises(OCRInferenceError, match="inference failed") as error:
        await service.recognize_preprocessed_image(make_image("PNG"))
    assert "private model internals" not in str(error.value)


@pytest.mark.anyio
async def test_multiple_pages_have_unique_region_ids_and_preserve_page_numbers() -> None:
    result = _paddle_result(["page text"], boxes=[[10, 10, 80, 30]])
    engine = FakeEngine([result, result])
    service = PaddleOCRService(engine_registry=PaddleOCREngineRegistry(lambda _profile: engine))
    document = await service.recognize_preprocessed_pages(
        "multi",
        [(2, make_image("PNG", (100, 50))), (1, make_image("PNG", (100, 50)))],
    )
    assert [page.page_number for page in document.pages] == [1, 2]
    assert [region.page_number for region in document.regions] == [1, 2]
    assert [region.region_id for region in document.regions] == [
        "page-0001-region-000001",
        "page-0002-region-000001",
    ]


@pytest.mark.anyio
async def test_multpage_pdf_session_runs_preprocessing_and_ocr_per_page(tmp_path: Path) -> None:
    store = TemporaryDocumentSessionStore(tmp_path / "sessions", ttl_seconds=60)
    metadata = await DocumentIngestionService(session_store=store).ingest(
        "sample.pdf", make_pdf([(200, 300), (300, 400)])
    )
    engine = FakeEngine(
        [
            _paddle_result(["page one"], boxes=[[10, 10, 100, 35]]),
            _paddle_result(["page two"], boxes=[[10, 10, 100, 35]]),
        ]
    )
    service = PaddleOCRService(
        engine_registry=PaddleOCREngineRegistry(lambda _profile: engine),
        session_store=store,
    )
    document = await service.recognize_session(metadata.session_id)
    assert [region.text for region in document.regions] == ["page one", "page two"]
    assert [region.page_number for region in document.regions] == [1, 2]
    assert len(document.pages) == 2


@pytest.mark.anyio
async def test_page_list_rejects_duplicate_or_invalid_page_numbers() -> None:
    engine = FakeEngine([])
    service = PaddleOCRService(engine_registry=PaddleOCREngineRegistry(lambda _profile: engine))
    with pytest.raises(ValueError, match="unique, one-based"):
        await service.recognize_preprocessed_pages(
            "bad", [(1, make_image("PNG")), (1, make_image("PNG"))]
        )
