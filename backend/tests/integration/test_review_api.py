"""Mocked API coverage for review, confirmation, and downloadable PDFs."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import pymupdf
from fastapi.testclient import TestClient

from app.main import create_app
from app.core.config import settings
from app.services.ingestion.service import DocumentIngestionService
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.pdf_generation.service import ReviewPDFGenerationService
from app.services.review.service import InformationReviewService
from tests.fixtures.document_factory import make_image
from tests.fixtures.review_factory import build_pipeline_result


class FakePipeline:
    def __init__(self, store):
        self.store = store
        self.calls = 0

    async def process_session(self, session_id, *, language="en"):
        self.calls += 1
        metadata = await self.store.get_session(session_id)
        return build_pipeline_result(metadata)


def make_app(tmp_path):
    store = TemporaryDocumentSessionStore(tmp_path / "sessions")
    pipeline = FakePipeline(store)
    ingestion = DocumentIngestionService(session_store=store)
    review = InformationReviewService(session_store=store, pipeline=pipeline)
    generator = ReviewPDFGenerationService()

    @asynccontextmanager
    async def test_lifespan(_app):
        yield

    app = create_app(lifespan=test_lifespan)
    app.state.session_store = store
    app.state.document_ingestion = ingestion
    app.state.document_pipeline = pipeline
    app.state.information_review = review
    app.state.review_pdf_generator = generator
    return app, store, pipeline


def test_review_update_confirmation_and_pdf_download(tmp_path):
    app, _store, pipeline = make_app(tmp_path)
    with TestClient(app) as client:
        upload = client.post(
            "/api/documents/ingest",
            files={"upload": ("synthetic.png", make_image("PNG"), "image/png")},
        )
        assert upload.status_code == 201
        session_id = upload.json()["session_id"]

        review_response = client.post(f"/api/reviews/{session_id}")
        assert review_response.status_code == 200
        assert review_response.headers["cache-control"] == "no-store"
        review = review_response.json()
        assert pipeline.calls == 1
        assert "source_text" not in review["fields"][0]
        assert review["fields"][2]["evidence_status"] == "insufficient"
        assert client.post(f"/api/reviews/{session_id}").status_code == 200
        assert pipeline.calls == 1
        assert client.get(f"/api/reviews/{session_id}").json() == review

        blocked = client.post(f"/api/reviews/{session_id}/pdf")
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "review_not_confirmed"

        updated = client.patch(
            f"/api/reviews/{session_id}",
            json={"updates": [
                {"field_id": field["field_id"], "reviewed": True}
                for field in review["fields"][:2]
            ] + [{
                "field_id": review["fields"][2]["field_id"],
                "value": "Customer checked value",
                "reviewed": True,
            }]},
        )
        assert updated.status_code == 200
        corrected = updated.json()["fields"][2]
        assert corrected["original_value"] == "not present in source"
        assert corrected["current_value"] == "Customer checked value"
        assert corrected["value_origin"] == "customer_correction"
        assert corrected["evidence_status"] == "insufficient"
        assert corrected["source_region_ids"] == review["fields"][2]["source_region_ids"]

        confirmation = client.post(
            f"/api/reviews/{session_id}/confirm", json={"confirmed": True}
        )
        assert confirmation.status_code == 200
        assert confirmation.json()["confirmed"] is True
        pdf = client.post(f"/api/reviews/{session_id}/pdf")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.headers["cache-control"] == "no-store"
        assert "attachment" in pdf.headers["content-disposition"]
        with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
            text = "".join(page.get_text() for page in document)
            assert "Customer checked value" in text
            assert "Raw OCR" not in text
        assert not list((_store.root / session_id).rglob("*.pdf"))

        after_confirmation = client.patch(
            f"/api/reviews/{session_id}",
            json={"updates": [{
                "field_id": review["fields"][0]["field_id"],
                "value": "Changed after confirmation",
                "reviewed": True,
            }]},
        )
        assert after_confirmation.status_code == 200
        assert after_confirmation.json()["confirmed"] is False
        assert after_confirmation.json()["confirmed_at"] is None
        blocked_again = client.post(f"/api/reviews/{session_id}/pdf")
        assert blocked_again.status_code == 409
        reconfirmed = client.post(
            f"/api/reviews/{session_id}/confirm", json={"confirmed": True}
        )
        assert reconfirmed.status_code == 200
        assert client.post(f"/api/reviews/{session_id}/pdf").status_code == 200

        malformed = client.patch(
            f"/api/reviews/{session_id}", json={"updates": [{"field_id": "x", "value": "z", "unexpected": True}]}
        )
        assert malformed.status_code == 422
        assert malformed.json()["error"]["code"] == "request_invalid"


def test_reviews_are_session_isolated_and_expiry_removes_review_data(tmp_path):
    app, store, pipeline = make_app(tmp_path)
    with TestClient(app) as client:
        first = client.post("/api/documents/ingest", files={"upload": ("one.png", make_image("PNG"), "image/png")}).json()
        second = client.post("/api/documents/ingest", files={"upload": ("two.png", make_image("PNG"), "image/png")}).json()
        first_review = client.post(f"/api/reviews/{first['session_id']}").json()
        second_review = client.post(f"/api/reviews/{second['session_id']}").json()
        assert pipeline.calls == 2
        assert first_review["session_id"] != second_review["session_id"]
        assert first_review["fields"][0]["field_id"] != second_review["fields"][0]["field_id"]

        cross_session = client.patch(
            f"/api/reviews/{first['session_id']}",
            json={"updates": [{"field_id": second_review["fields"][0]["field_id"], "reviewed": True}]},
        )
        assert cross_session.status_code == 422

        session_dir = store.root / first["session_id"]
        current = asyncio.run(store.get_session(first["session_id"]))
        asyncio.run(store.update_metadata(current.model_copy(update={
            "expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)
        })))
        expired = client.get(f"/api/reviews/{first['session_id']}")
        assert expired.status_code == 410
        assert not session_dir.exists()
        assert client.post(f"/api/reviews/{first['session_id']}/pdf").status_code == 404

        second_current = asyncio.run(store.get_session(second["session_id"]))
        asyncio.run(store.update_metadata(second_current.model_copy(update={
            "expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)
        })))
        pdf_for_expired = client.post(f"/api/reviews/{second['session_id']}/pdf")
        assert pdf_for_expired.status_code == 410

        invalid = client.get("/api/reviews/not-a-session")
        assert invalid.status_code == 404
        assert invalid.json()["error"]["code"] == "session_not_found"


def test_default_lifespan_initializes_review_services_and_closes_ollama(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "document_temp_dir", tmp_path / "runtime-sessions")
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert app.state.information_review.session_store is app.state.session_store
        assert isinstance(app.state.review_pdf_generator, ReviewPDFGenerationService)
        ollama = app.state.extraction._ollama_client
        assert not ollama._http_client.is_closed
    assert ollama._http_client.is_closed
