"""Mocked end-to-end coverage across ingestion, OCR, extraction, and evidence."""

from contextlib import asynccontextmanager
import asyncio
from datetime import datetime, timedelta, timezone
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.core.config import settings
from app.services.extraction.exceptions import ExtractionInvalidJSONError
from app.services.evidence.verifier import EvidenceVerifier
from app.services.extraction.service import InformationExtractionService
from app.services.ingestion.service import DocumentIngestionService
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.ocr.engine import PaddleOCREngineRegistry
from app.services.ocr.service import PaddleOCRService
from app.services.ollama.client import OllamaClient
from app.services.ollama.exceptions import OllamaConnectionError, OllamaTimeoutError
from app.services.pipeline.orchestrator import DocumentProcessingPipeline
from app.services.preprocessing.pipeline import ImagePreprocessingPipeline
from tests.fixtures.document_factory import make_image, make_pdf


class FakeEngine:
    def predict(self, _pixels):
        return [{
            "rec_texts": ["Rotor index: R-4"],
            "rec_scores": [0.98],
            "rec_boxes": [[2, 2, 30, 15]],
        }]


def make_components(tmp_path, *, response_factory=None, engine=None):
    store = TemporaryDocumentSessionStore(tmp_path / "sessions", ttl_seconds=60)
    engine = engine or FakeEngine()

    def model_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["stream"] is False
        assert payload["model"] == "qwen3:4b"
        response_text = response_factory(payload) if response_factory else json.dumps({
            "fields": [{
                "semantic_key": "rotor index",
                "original_label": "Rotor index",
                "value": "R-4",
                "status": "extracted",
                "source_text": "Rotor index: R-4",
                "source_region_ids": ["page-0001-region-000001"],
                "candidates": [],
                "ambiguity": None,
            }],
            "status": "complete",
            "ambiguities": [],
        })
        return httpx.Response(200, json={"model": "qwen3:4b", "response": response_text, "done": True})

    ollama = OllamaClient(http_client=httpx.AsyncClient(transport=httpx.MockTransport(model_handler)))
    preprocessing = ImagePreprocessingPipeline(session_store=store)
    ocr = PaddleOCRService(
        session_store=store,
        preprocessing_pipeline=preprocessing,
        engine_registry=PaddleOCREngineRegistry(lambda _profile: engine),
    )
    extraction = InformationExtractionService(ollama)
    pipeline = DocumentProcessingPipeline(
        session_store=store,
        preprocessing=preprocessing,
        ocr=ocr,
        extraction=extraction,
        evidence_verifier=EvidenceVerifier(),
    )
    ingestion = DocumentIngestionService(session_store=store)
    return store, ollama, ingestion, pipeline


async def _image_pipeline_runs_all_stages_and_verifies_evidence(tmp_path):
    store, client, ingestion, pipeline = make_components(tmp_path)
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        result = await pipeline.process_session(metadata.session_id)
        assert result.session.session_id == metadata.session_id
        assert result.ocr_document.pages[0].page_number == 1
        assert result.ocr_document.regions[0].region_id == "page-0001-region-000001"
        assert result.extraction.fields[0].source_region_ids == ["page-0001-region-000001"]
        assert result.evidence_report.fields[0].field_index == 0
        assert result.evidence_report.fields[0].result.status == "supported"
    finally:
        await client.aclose()


async def _pdf_multi_page_preserves_page_numbers_and_region_ids(tmp_path):
    def response_for(_payload):
        return json.dumps({"fields": [
            {"semantic_key": "page one label", "original_label": "Rotor index", "value": "R-4", "status": "extracted", "source_text": "Rotor index: R-4", "source_region_ids": ["page-0001-region-000001"], "candidates": [], "ambiguity": None},
            {"semantic_key": "page two label", "original_label": "Rotor index", "value": "R-4", "status": "extracted", "source_text": "Rotor index: R-4", "source_region_ids": ["page-0002-region-000001"], "candidates": [], "ambiguity": None},
        ], "status": "complete", "ambiguities": []})

    store, client, ingestion, pipeline = make_components(tmp_path, response_factory=response_for)
    try:
        metadata = await ingestion.ingest("sample.pdf", make_pdf([(200, 300), (200, 300)]))
        result = await pipeline.process_session(metadata.session_id)
        assert [page.page_number for page in result.ocr_document.pages] == [1, 2]
        assert [region.region_id for region in result.ocr_document.regions] == [
            "page-0001-region-000001", "page-0002-region-000001"
        ]
        assert [item.field_index for item in result.evidence_report.fields] == [0, 1]
        assert all(item.result.status == "supported" for item in result.evidence_report.fields)
    finally:
        await client.aclose()


async def _empty_ocr_skips_model_and_returns_empty_extraction(tmp_path):
    class EmptyEngine:
        def predict(self, _pixels):
            return [{"rec_texts": [], "rec_scores": [], "rec_boxes": []}]

    store, client, ingestion, pipeline = make_components(tmp_path, engine=EmptyEngine())
    try:
        metadata = await ingestion.ingest("empty.png", make_image("PNG"))
        result = await pipeline.process_session(metadata.session_id)
        assert result.status == "empty"
        assert result.extraction.status == "empty"
        assert result.evidence_report.fields == []
    finally:
        await client.aclose()


async def _unsupported_value_is_marked_insufficient(tmp_path):
    def response_for(_payload):
        return json.dumps({"fields": [{
            "semantic_key": "rotor index", "original_label": "Rotor index",
            "value": "X-999", "status": "extracted", "source_text": "Rotor index: R-4",
            "source_region_ids": ["page-0001-region-000001"], "candidates": [], "ambiguity": None,
        }], "status": "complete", "ambiguities": []})

    _, client, ingestion, pipeline = make_components(tmp_path, response_factory=response_for)
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        result = await pipeline.process_session(metadata.session_id)
        assert result.evidence_report.fields[0].result.status == "insufficient"
    finally:
        await client.aclose()


async def _ambiguous_candidates_are_preserved(tmp_path):
    def response_for(_payload):
        return json.dumps({"fields": [{
            "semantic_key": "ambiguous reading", "original_label": None,
            "value": "R-4", "status": "ambiguous", "source_text": "Rotor index: R-4",
            "source_region_ids": ["page-0001-region-000001"], "candidates": ["R-4", "R-A"],
            "ambiguity": "The final character is unclear.",
        }], "status": "partial", "ambiguities": ["The final character is unclear."]})

    _, client, ingestion, pipeline = make_components(tmp_path, response_factory=response_for)
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        result = await pipeline.process_session(metadata.session_id)
        assert result.extraction.fields[0].candidates == ["R-4", "R-A"]
        assert result.evidence_report.fields[0].result.status == "ambiguous"
    finally:
        await client.aclose()


async def _invalid_model_json_fails_without_empty_result(tmp_path):
    _, client, ingestion, pipeline = make_components(tmp_path, response_factory=lambda _payload: "not json")
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        with pytest.raises(ExtractionInvalidJSONError):
            await pipeline.process_session(metadata.session_id)
    finally:
        await client.aclose()


async def _model_transport_failures_keep_typed_errors(tmp_path, failure, expected):
    _, client, ingestion, pipeline = make_components(tmp_path)
    await client.aclose()

    def failing_handler(_request):
        raise failure("mock failure")

    failing_client = OllamaClient(http_client=httpx.AsyncClient(transport=httpx.MockTransport(failing_handler)))
    pipeline.extraction = InformationExtractionService(failing_client)
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        with pytest.raises(expected):
            await pipeline.process_session(metadata.session_id)
    finally:
        await failing_client.aclose()


async def _preprocessing_failure_stops_the_pipeline(tmp_path):
    from app.services.preprocessing.exceptions import ImageProcessingError

    _, client, ingestion, pipeline = make_components(tmp_path)

    class FailingPreprocessor:
        def preprocess(self, *_args, **_kwargs):
            raise ImageProcessingError("private path must not escape")

    pipeline.preprocessing = FailingPreprocessor()
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        with pytest.raises(ImageProcessingError):
            await pipeline.process_session(metadata.session_id)
    finally:
        await client.aclose()


async def _ocr_failure_stops_the_pipeline(tmp_path):
    from app.services.ocr.exceptions import OCRInferenceError

    class BrokenEngine:
        def predict(self, _pixels):
            raise RuntimeError("private OCR detail")

    _, client, ingestion, pipeline = make_components(tmp_path, engine=BrokenEngine())
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        with pytest.raises(OCRInferenceError):
            await pipeline.process_session(metadata.session_id)
    finally:
        await client.aclose()


def test_api_ingest_and_safe_get_session(tmp_path):
    store, client, ingestion, pipeline = make_components(tmp_path)

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app = create_app(lifespan=test_lifespan)
    app.state.session_store = store
    app.state.document_ingestion = ingestion
    app.state.document_pipeline = pipeline
    try:
        with TestClient(app) as api:
            uploaded = api.post("/api/documents/ingest", files={"upload": ("private-name.png", make_image("PNG"), "image/png")})
            assert uploaded.status_code == 201
            body = uploaded.json()
            assert body["session_id"]
            assert "original_filename" not in body
            assert "private-name" not in uploaded.text
            fetched = api.get(f"/api/sessions/{body['session_id']}")
            assert fetched.status_code == 200
            assert fetched.json()["session_id"] == body["session_id"]
            assert api.post("/api/documents/extract", json={"session_id": "x"}).status_code == 404
            completed = api.post("/api/documents/extract", json={"session_id": body["session_id"]})
            assert completed.status_code == 200
            assert completed.json()["evidence_report"]["fields"][0]["result"]["status"] == "supported"
            missing = api.get("/api/sessions/" + "A" * 43)
            assert missing.status_code == 404
            assert missing.json()["error"]["code"] == "session_not_found"
    finally:
        import asyncio
        asyncio.run(client.aclose())


def test_default_application_lifespan_composes_and_closes_services(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "document_temp_dir", tmp_path / "runtime-sessions")
    app = create_app()
    with TestClient(app) as api:
        assert api.get("/api/health").json() == {"status": "ok"}
        assert app.state.session_store.root == tmp_path / "runtime-sessions"
        assert app.state.document_pipeline.session_store is app.state.session_store


async def _expired_session_is_reported_and_cleaned(tmp_path):
    store, client, ingestion, pipeline = make_components(tmp_path)
    try:
        metadata = await ingestion.ingest("sample.png", make_image("PNG"))
        expired = metadata.model_copy(update={"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
        await store.update_metadata(expired)
        from app.services.ingestion.exceptions import SessionExpiredError
        with pytest.raises(SessionExpiredError):
            await pipeline.process_session(metadata.session_id)
        assert not (store.root / metadata.session_id).exists()
    finally:
        await client.aclose()


def test_image_pipeline_runs_all_stages_and_verifies_evidence(tmp_path):
    asyncio.run(_image_pipeline_runs_all_stages_and_verifies_evidence(tmp_path))


def test_pdf_multi_page_preserves_page_numbers_and_region_ids(tmp_path):
    asyncio.run(_pdf_multi_page_preserves_page_numbers_and_region_ids(tmp_path))


def test_empty_ocr_skips_model_and_returns_empty_extraction(tmp_path):
    asyncio.run(_empty_ocr_skips_model_and_returns_empty_extraction(tmp_path))


def test_unsupported_value_is_marked_insufficient(tmp_path):
    asyncio.run(_unsupported_value_is_marked_insufficient(tmp_path))


def test_ambiguous_candidates_are_preserved(tmp_path):
    asyncio.run(_ambiguous_candidates_are_preserved(tmp_path))


def test_invalid_model_json_fails_without_empty_result(tmp_path):
    asyncio.run(_invalid_model_json_fails_without_empty_result(tmp_path))


def test_model_connection_failure_is_preserved(tmp_path):
    asyncio.run(_model_transport_failures_keep_typed_errors(tmp_path, httpx.ConnectError, OllamaConnectionError))


def test_model_timeout_is_preserved(tmp_path):
    asyncio.run(_model_transport_failures_keep_typed_errors(tmp_path, httpx.ReadTimeout, OllamaTimeoutError))


def test_preprocessing_failure_stops_pipeline(tmp_path):
    asyncio.run(_preprocessing_failure_stops_the_pipeline(tmp_path))


def test_ocr_failure_stops_pipeline(tmp_path):
    asyncio.run(_ocr_failure_stops_the_pipeline(tmp_path))


def test_expired_session_is_reported_and_cleaned(tmp_path):
    asyncio.run(_expired_session_is_reported_and_cleaned(tmp_path))
