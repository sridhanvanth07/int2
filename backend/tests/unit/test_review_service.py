"""Temporary review state, corrections, provenance, and confirmation tests."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.schemas.documents import DocumentPageMetadata
from app.schemas.review import ReviewFieldUpdate, ReviewUpdateRequest
from app.services.ingestion.exceptions import SessionExpiredError, SessionNotFoundError
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.review.exceptions import ReviewIncompleteError
from app.services.review.service import InformationReviewService
from tests.fixtures.review_factory import build_pipeline_result


class FakePipeline:
    def __init__(self, store):
        self.store = store
        self.calls = 0
        self.failure = None

    async def process_session(self, session_id, *, language="en"):
        self.calls += 1
        await asyncio.sleep(0.01)
        if self.failure is not None:
            raise self.failure
        metadata = await self.store.get_session(session_id)
        return build_pipeline_result(metadata)


async def make_service(tmp_path, *, ttl_seconds=60):
    store = TemporaryDocumentSessionStore(tmp_path / "sessions", ttl_seconds=ttl_seconds)
    now = datetime.now(timezone.utc)
    metadata = await store.create_session(
        original_content=b"synthetic",
        original_filename="synthetic.png",
        document_type="image",
        file_format="png",
        file_size_bytes=9,
        page_count=1,
        pages=[DocumentPageMetadata(page_number=1, source_width=100, source_height=100, source_unit="pixels")],
        pdf_metadata_available=None,
    )
    pipeline = FakePipeline(store)
    return store, metadata, pipeline, InformationReviewService(session_store=store, pipeline=pipeline)


@pytest.mark.anyio
async def test_review_creation_is_generic_provenance_preserving_and_cached(tmp_path):
    store, metadata, pipeline, review_service = await make_service(tmp_path)
    state = await review_service.create_or_get(metadata.session_id)
    again = await review_service.create_or_get(metadata.session_id)

    assert len(state.fields) == 3
    assert state.fields[0].semantic_key == "vector identifier"
    assert state.fields[0].original_label is None
    assert state.fields[0].source_region_ids == ["page-0001-region-000001"]
    assert state.fields[0].evidence_references[0].region_id == "page-0001-region-000001"
    assert state.fields[0].evidence_references[0].page_number == 1
    assert state.fields[1].candidates == ["Alpha", "Beta"]
    assert state.fields[1].evidence_status == "ambiguous"
    assert state.fields[2].evidence_status == "insufficient"
    assert state.fields[2].original_value == "not present in source"
    assert state.fields[2].missing_value is False
    assert "source_text" not in state.fields[0].model_dump()
    assert state.ambiguities == ["The term has multiple candidates."]
    assert again == state
    assert pipeline.calls == 1
    assert (store.root / metadata.session_id / "review.json").is_file()


@pytest.mark.anyio
async def test_customer_correction_preserves_original_and_does_not_upgrade_evidence(tmp_path):
    _, metadata, _, review_service = await make_service(tmp_path)
    state = await review_service.create_or_get(metadata.session_id)
    target = state.fields[2]

    updated = await review_service.update(
        metadata.session_id,
        [ReviewFieldUpdate(field_id=target.field_id, value="Corrected by customer", reviewed=True)],
    )
    corrected = updated.fields[2]
    assert corrected.original_value == "not present in source"
    assert corrected.current_value == "Corrected by customer"
    assert corrected.value_origin == "customer_correction"
    assert corrected.corrected is True
    assert corrected.evidence_status == "insufficient"
    assert corrected.source_region_ids == target.source_region_ids
    assert updated.confirmed is False


@pytest.mark.anyio
async def test_edit_after_confirmation_requires_confirmation_again(tmp_path):
    _, metadata, _, review_service = await make_service(tmp_path)
    state = await review_service.create_or_get(metadata.session_id)
    await review_service.update(
        metadata.session_id,
        [ReviewFieldUpdate(field_id=field.field_id, reviewed=True) for field in state.fields],
    )
    initial_confirmation = await review_service.confirm(metadata.session_id)
    assert initial_confirmation.confirmed is True

    modified = await review_service.update(
        metadata.session_id,
        [ReviewFieldUpdate(field_id=initial_confirmation.fields[0].field_id, value="Changed", reviewed=True)],
    )
    assert modified.confirmed is False
    assert modified.confirmed_at is None
    reloaded = await review_service.get(metadata.session_id)
    assert reloaded.confirmed is False
    renewed_confirmation = await review_service.confirm(metadata.session_id)
    assert renewed_confirmation.confirmed is True
    assert renewed_confirmation.confirmed_at > initial_confirmation.confirmed_at


@pytest.mark.anyio
async def test_confirmation_requires_every_field_and_updates_are_validated(tmp_path):
    _, metadata, _, review_service = await make_service(tmp_path)
    state = await review_service.create_or_get(metadata.session_id)
    with pytest.raises(ReviewIncompleteError):
        await review_service.confirm(metadata.session_id)

    marked = await review_service.update(
        metadata.session_id,
        [ReviewFieldUpdate(field_id=item.field_id, reviewed=True) for item in state.fields],
    )
    confirmed = await review_service.confirm(metadata.session_id)
    assert all(field.reviewed for field in marked.fields)
    assert confirmed.confirmed is True
    assert confirmed.confirmed_at is not None
    with pytest.raises(SessionNotFoundError):
        await review_service.get("A" * 43)
    with pytest.raises(SessionNotFoundError):
        await review_service.create_or_get("invalid")


@pytest.mark.anyio
async def test_concurrent_creation_runs_pipeline_once_and_returns_one_state(tmp_path):
    _, metadata, pipeline, review_service = await make_service(tmp_path)
    states = await asyncio.gather(*[
        review_service.create_or_get(metadata.session_id) for _ in range(12)
    ])
    assert pipeline.calls == 1
    assert all(state == states[0] for state in states)


@pytest.mark.anyio
async def test_failed_pipeline_does_not_persist_a_valid_or_partial_review(tmp_path):
    store, metadata, pipeline, review_service = await make_service(tmp_path)
    pipeline.failure = RuntimeError("synthetic extraction failure")
    with pytest.raises(RuntimeError):
        await review_service.create_or_get(metadata.session_id)
    assert not (store.root / metadata.session_id / "review.json").exists()

    pipeline.failure = None
    result = await review_service.create_or_get(metadata.session_id)
    assert result.confirmed is False
    assert all(not field.reviewed for field in result.fields)


@pytest.mark.anyio
async def test_session_expiry_removes_review_state(tmp_path):
    store, metadata, _, review_service = await make_service(tmp_path)
    await review_service.create_or_get(metadata.session_id)
    session_dir = store.root / metadata.session_id
    assert (session_dir / "review.json").exists()
    current = await store.get_session(metadata.session_id)
    await store.update_metadata(
        current.model_copy(update={"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
    )
    with pytest.raises(SessionExpiredError):
        await review_service.get(metadata.session_id)
    assert not session_dir.exists()


def test_review_update_rejects_duplicates_and_empty_updates():
    with pytest.raises(ValueError):
        ReviewUpdateRequest(updates=[])
    with pytest.raises(ValueError):
        ReviewUpdateRequest(updates=[
            {"field_id": "a", "reviewed": True},
            {"field_id": "a", "value": "duplicate"},
        ])
    with pytest.raises(ValueError):
        ReviewFieldUpdate(field_id="a")
