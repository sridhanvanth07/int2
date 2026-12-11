from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services.ingestion import DocumentIngestionService, TemporaryDocumentSessionStore
from app.services.ingestion.exceptions import (
    DocumentProcessingError,
    SessionExpiredError,
    SessionNotFoundError,
    UploadSizeLimitError,
    UnsafeFilenameError,
)
from app.services.ingestion.validation import DocumentValidationService
from app.services.pdf_rendering.inspection import PDFInspectionService
from app.services.pdf_rendering.renderer import PDFRenderingService
from tests.fixtures.document_factory import make_image, make_pdf


def build_service(
    root: Path,
    *,
    ttl_seconds: int = 1800,
    max_upload_bytes: int = 10 * 1024 * 1024,
    max_pdf_pages: int = 30,
    renderer: PDFRenderingService | None = None,
) -> tuple[DocumentIngestionService, TemporaryDocumentSessionStore]:
    store = TemporaryDocumentSessionStore(root, ttl_seconds=ttl_seconds)
    service = DocumentIngestionService(
        validator=DocumentValidationService(max_upload_bytes=max_upload_bytes),
        session_store=store,
        pdf_inspector=PDFInspectionService(max_pages=max_pdf_pages),
        pdf_renderer=renderer or PDFRenderingService(dpi=72),
    )
    return service, store


@pytest.mark.anyio
async def test_session_creation_metadata_and_original_image_storage(tmp_path: Path) -> None:
    service, store = build_service(tmp_path / "sessions")
    content = make_image("PNG", (50, 30))

    metadata = await service.ingest("camera-capture.png", content)
    loaded = await store.get_session(metadata.session_id)

    assert metadata.processing_status == "ready"
    assert metadata.file_size_bytes == len(content)
    assert metadata.page_count == 1
    assert metadata.pages[0].source_unit == "pixels"
    assert (metadata.pages[0].source_width, metadata.pages[0].source_height) == (50, 30)
    assert loaded.session_id == metadata.session_id
    assert await store.read_original(metadata.session_id) == content
    assert "path" not in metadata.model_dump()


@pytest.mark.anyio
async def test_session_ids_are_unique_and_sessions_are_isolated(tmp_path: Path) -> None:
    service, store = build_service(tmp_path / "sessions")
    first_bytes = make_image("PNG", (20, 20))
    second_bytes = make_image("JPEG", (22, 21))

    first = await service.ingest("first.png", first_bytes)
    second = await service.ingest("second.jpeg", second_bytes)

    assert first.session_id != second.session_id
    assert await store.read_original(first.session_id) == first_bytes
    assert await store.read_original(second.session_id) == second_bytes
    assert (tmp_path / "sessions" / first.session_id).is_dir()
    assert (tmp_path / "sessions" / second.session_id).is_dir()


@pytest.mark.anyio
async def test_explicit_deletion_removes_original_and_rendered_pages(tmp_path: Path) -> None:
    service, store = build_service(tmp_path / "sessions")
    metadata = await service.ingest("two-pages.pdf", make_pdf([(200, 300), (300, 400)]))
    session_path = tmp_path / "sessions" / metadata.session_id

    assert (session_path / "original.pdf").is_file()
    assert (session_path / "rendered" / "page-0001.png").is_file()
    assert (session_path / "rendered" / "page-0002.png").is_file()
    assert await store.delete_session(metadata.session_id) is True
    assert not session_path.exists()
    assert await store.delete_session(metadata.session_id) is False


@pytest.mark.anyio
async def test_expired_session_cleanup_removes_original_and_rendered_pages(
    tmp_path: Path,
) -> None:
    service, store = build_service(tmp_path / "sessions", ttl_seconds=60)
    metadata = await service.ingest("expired.pdf", make_pdf([(200, 300), (300, 400)]))
    session_path = tmp_path / "sessions" / metadata.session_id
    expired_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await store.update_metadata(metadata.model_copy(update={"expires_at": expired_at}))

    removed = await store.cleanup_expired_sessions(now=datetime.now(timezone.utc))

    assert removed == 1
    assert not session_path.exists()


@pytest.mark.anyio
async def test_retrieving_expired_session_removes_it(tmp_path: Path) -> None:
    service, store = build_service(tmp_path / "sessions")
    metadata = await service.ingest("expired.png", make_image("PNG"))
    session_path = tmp_path / "sessions" / metadata.session_id
    expired_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await store.update_metadata(metadata.model_copy(update={"expires_at": expired_at}))

    with pytest.raises(SessionExpiredError):
        await store.get_session(metadata.session_id)
    assert not session_path.exists()


@pytest.mark.anyio
async def test_missing_session_is_reported(tmp_path: Path) -> None:
    _, store = build_service(tmp_path / "sessions")
    with pytest.raises(SessionNotFoundError):
        await store.get_session("A" * 43)


@pytest.mark.anyio
async def test_path_traversal_session_id_is_rejected(tmp_path: Path) -> None:
    _, store = build_service(tmp_path / "sessions")
    with pytest.raises(SessionNotFoundError):
        await store.get_session("../outside")


@pytest.mark.anyio
@pytest.mark.parametrize("filename", ["../outside.png", "..\\outside.png", "C:\\outside.png"])
async def test_path_traversal_filename_is_rejected(tmp_path: Path, filename: str) -> None:
    service, _ = build_service(tmp_path / "sessions")
    with pytest.raises(UnsafeFilenameError):
        await service.ingest(filename, make_image("PNG"))


@pytest.mark.anyio
async def test_upload_size_limit_is_used_by_ingestion(tmp_path: Path) -> None:
    content = make_image("PNG")
    service, _ = build_service(tmp_path / "sessions", max_upload_bytes=len(content) - 1)
    with pytest.raises(UploadSizeLimitError):
        await service.ingest("too-large.png", content)


@pytest.mark.anyio
async def test_render_failure_removes_partial_session_and_pages(tmp_path: Path) -> None:
    class FailingRenderer(PDFRenderingService):
        def _render_page(self, page, output_path, matrix):
            if output_path.name == "page-0002.png":
                raise RuntimeError("synthetic render failure")
            return super()._render_page(page, output_path, matrix)

    service, _ = build_service(
        tmp_path / "sessions", renderer=FailingRenderer(dpi=72)
    )
    with pytest.raises(DocumentProcessingError):
        await service.ingest("render-fails.pdf", make_pdf([(200, 300), (300, 400)]))

    assert list((tmp_path / "sessions").iterdir()) == []
