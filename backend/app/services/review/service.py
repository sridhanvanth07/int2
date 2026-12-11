"""Create and update temporary, provenance-preserving review state."""

import asyncio
from datetime import datetime, timezone
from uuid import uuid4
from weakref import WeakValueDictionary

from pydantic import ValidationError

from app.schemas.pipeline import DocumentPipelineResponse
from app.schemas.review import (
    OCRLanguage,
    ReviewEvidenceReference,
    ReviewField,
    ReviewFieldUpdate,
    ReviewState,
)
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.pipeline.orchestrator import DocumentProcessingPipeline
from app.services.review.exceptions import (
    ReviewIncompleteError,
    ReviewNotFoundError,
    ReviewStateError,
)


class InformationReviewService:
    """Map Phase 7 results to session-scoped review data; never mutate originals."""

    def __init__(
        self,
        *,
        session_store: TemporaryDocumentSessionStore,
        pipeline: DocumentProcessingPipeline,
    ) -> None:
        self.session_store = session_store
        self.pipeline = pipeline
        self._state_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
        self._locks_guard = asyncio.Lock()

    async def create_or_get(
        self, session_id: str, *, language: OCRLanguage = "en"
    ) -> ReviewState:
        lock = await self._lock_for(session_id)
        async with lock:
            await self.session_store.get_session(session_id)
            existing = await self._read_state(session_id)
            if existing is not None:
                return existing
            result = await self.pipeline.process_session(session_id, language=language)
            state = self._from_pipeline_result(result)
            await self._write_state(state)
            return state

    async def get(self, session_id: str) -> ReviewState:
        await self.session_store.get_session(session_id)
        state = await self._read_state(session_id)
        if state is None:
            raise ReviewNotFoundError("Review data was not found for this session")
        return state

    async def update(
        self, session_id: str, updates: list[ReviewFieldUpdate]
    ) -> ReviewState:
        lock = await self._lock_for(session_id)
        async with lock:
            state = await self.get(session_id)
            fields_by_id = {field.field_id: field for field in state.fields}
            unknown = {update.field_id for update in updates}.difference(fields_by_id)
            if unknown:
                raise ReviewStateError("An update referenced an unknown review field")

            changed_fields: list[ReviewField] = []
            now = datetime.now(timezone.utc)
            updates_by_id = {update.field_id: update for update in updates}
            for field in state.fields:
                update = updates_by_id.get(field.field_id)
                if update is None:
                    changed_fields.append(field)
                    continue
                values: dict[str, object] = {}
                if "value" in update.model_fields_set:
                    value = update.value
                    is_correction = value != field.original_value
                    values.update(
                        current_value=value,
                        value_origin="customer_correction" if is_correction else "extraction",
                        corrected=is_correction,
                        missing_value=value is None or not value.strip(),
                    )
                if update.reviewed is not None:
                    values["reviewed"] = update.reviewed
                changed_fields.append(field.model_copy(update=values))

            result = state.model_copy(
                update={
                    "fields": changed_fields,
                    "confirmed": False,
                    "confirmed_at": None,
                    "updated_at": now,
                }
            )
            await self._write_state(result)
            return result

    async def confirm(self, session_id: str) -> ReviewState:
        lock = await self._lock_for(session_id)
        async with lock:
            state = await self.get(session_id)
            if any(not field.reviewed for field in state.fields):
                raise ReviewIncompleteError("Every review field must be reviewed before confirmation")
            now = datetime.now(timezone.utc)
            confirmed = state.model_copy(
                update={"confirmed": True, "confirmed_at": now, "updated_at": now}
            )
            await self._write_state(confirmed)
            return confirmed

    async def _lock_for(self, session_id: str) -> asyncio.Lock:
        async with self._locks_guard:
            lock = self._state_locks.get(session_id)
            if lock is None:
                lock = asyncio.Lock()
                self._state_locks[session_id] = lock
            return lock

    @staticmethod
    def _from_pipeline_result(result: DocumentPipelineResponse) -> ReviewState:
        extraction = result.extraction
        report = result.evidence_report
        if report.document_id != result.ocr_document.document_id:
            raise ReviewStateError("Evidence report does not match the OCR document")
        if len(report.fields) != len(extraction.fields) or any(
            item.field_index != index for index, item in enumerate(report.fields)
        ):
            raise ReviewStateError("Evidence report field ordering does not match extraction")

        fields = [
            ReviewField(
                field_id=uuid4().hex,
                semantic_key=field.semantic_key,
                original_label=field.original_label,
                original_value=field.value,
                current_value=field.value,
                missing_value=field.value is None or not field.value.strip(),
                extraction_status=field.status,
                evidence_status=report.fields[index].result.status,
                source_region_ids=list(field.source_region_ids),
                evidence_references=[
                    ReviewEvidenceReference(
                        region_id=reference.region_id,
                        page_number=reference.page_number,
                    )
                    for reference in report.fields[index].result.referenced_regions
                ],
                candidates=list(field.candidates),
                ambiguity=field.ambiguity,
                evidence_issues=list(report.fields[index].result.issues),
            )
            for index, field in enumerate(extraction.fields)
        ]
        now = datetime.now(timezone.utc)
        return ReviewState(
            session_id=result.session.session_id,
            document_id=result.session.document_id,
            extraction_status=extraction.status,
            fields=fields,
            ambiguities=list(extraction.ambiguities),
            created_at=now,
            updated_at=now,
        )

    async def _read_state(self, session_id: str) -> ReviewState | None:
        payload = await self.session_store.read_review_state(session_id)
        if payload is None:
            return None
        try:
            state = ReviewState.model_validate_json(payload)
        except ValidationError:
            raise ReviewStateError("Stored review data is invalid") from None
        if state.session_id != session_id:
            raise ReviewStateError("Stored review data does not match its session")
        return state

    async def _write_state(self, state: ReviewState) -> None:
        await self.session_store.write_review_state(
            state.session_id, state.model_dump_json().encode("utf-8")
        )
