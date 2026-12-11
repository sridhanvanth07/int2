"""Temporary, isolated document sessions with explicit expiry and cleanup."""

import asyncio
import json
import re
import secrets
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.config import settings
from app.schemas.documents import (
    DocumentMetadata,
    DocumentPageMetadata,
    ProcessingStatus,
)
from app.services.ingestion.exceptions import (
    SessionExpiredError,
    SessionNotFoundError,
    SessionStorageError,
)

_SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")


class TemporaryDocumentSessionStore:
    """Store document bytes and rendered pages only under expiring session folders."""

    def __init__(self, root: Path | str | None = None, ttl_seconds: int | None = None) -> None:
        self.root = Path(root or settings.document_temp_dir).resolve()
        self.ttl_seconds = (
            settings.document_session_ttl_seconds if ttl_seconds is None else ttl_seconds
        )
        if self.ttl_seconds <= 0:
            raise ValueError("session expiry must be positive")
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise SessionStorageError("Temporary document storage is unavailable") from None

    async def create_session(
        self,
        *,
        original_content: bytes,
        original_filename: str,
        document_type: str,
        file_format: str,
        file_size_bytes: int,
        page_count: int,
        pages: list[DocumentPageMetadata],
        pdf_metadata_available: bool | None,
        processing_status: ProcessingStatus = "ready",
    ) -> DocumentMetadata:
        now = datetime.now(timezone.utc)
        metadata: DocumentMetadata | None = None
        session_dir: Path | None = None
        for _ in range(3):
            session_id = secrets.token_urlsafe(32)
            candidate = self._session_directory(session_id)
            try:
                candidate.mkdir(mode=0o700)
                session_dir = candidate
                break
            except FileExistsError:
                continue
            except OSError:
                raise SessionStorageError("Temporary document session could not be created") from None
        if session_dir is None:
            raise SessionStorageError("A unique temporary document session could not be created")

        try:
            (session_dir / "rendered").mkdir()
            metadata = DocumentMetadata(
                document_id=secrets.token_urlsafe(16),
                session_id=session_id,
                document_type=document_type,  # validated by Pydantic
                file_format=file_format,
                file_size_bytes=file_size_bytes,
                original_filename=original_filename,
                page_count=page_count,
                pdf_metadata_available=pdf_metadata_available,
                processing_status=processing_status,
                pages=pages,
                created_at=now,
                expires_at=now + timedelta(seconds=self.ttl_seconds),
            )
            original_path = session_dir / f"original.{file_format}"
            await asyncio.to_thread(self._write_new_file, original_path, original_content)
            await self._write_metadata(session_dir, metadata)
            return metadata
        except Exception as exc:
            await asyncio.to_thread(shutil.rmtree, session_dir, True)
            if isinstance(exc, (ValueError, TypeError)):
                raise
            raise SessionStorageError("Temporary document session could not be saved") from None

    async def update_metadata(self, metadata: DocumentMetadata) -> None:
        session_dir = self._session_directory(metadata.session_id)
        if not session_dir.is_dir():
            raise SessionNotFoundError("The document session was not found")
        await self._write_metadata(session_dir, metadata)

    async def read_review_state(self, session_id: str) -> bytes | None:
        """Read review JSON from a live session; expiration removes it with the session."""
        metadata = await self.get_session(session_id)
        source = self._session_directory(metadata.session_id) / "review.json"
        try:
            return await asyncio.to_thread(source.read_bytes)
        except FileNotFoundError:
            return None
        except OSError:
            raise SessionStorageError("Temporary review data could not be read") from None

    async def write_review_state(self, session_id: str, payload: bytes) -> None:
        """Atomically persist review JSON only inside its existing expiring session."""
        if not isinstance(payload, bytes):
            raise TypeError("review state must be encoded bytes")
        metadata = await self.get_session(session_id)
        session_dir = self._session_directory(metadata.session_id)
        try:
            await asyncio.to_thread(
                self._write_replace_file,
                session_dir / "review.json.tmp",
                session_dir / "review.json",
                payload,
            )
        except OSError:
            temporary = session_dir / "review.json.tmp"
            try:
                await asyncio.to_thread(temporary.unlink, missing_ok=True)
            except OSError:
                pass
            raise SessionStorageError("Temporary review data could not be saved") from None

    async def get_session(
        self, session_id: str, *, now: datetime | None = None
    ) -> DocumentMetadata:
        session_dir = self._session_directory(session_id)
        if not session_dir.is_dir():
            raise SessionNotFoundError("The document session was not found")
        try:
            raw = await asyncio.to_thread((session_dir / "session.json").read_bytes)
            metadata = DocumentMetadata.model_validate_json(raw)
        except FileNotFoundError:
            raise SessionStorageError("Document session metadata is unavailable") from None
        except (ValueError, OSError):
            raise SessionStorageError("Document session metadata is invalid") from None
        if metadata.session_id != session_id:
            raise SessionStorageError("Document session metadata is invalid")
        current_time = now or datetime.now(timezone.utc)
        if metadata.expires_at <= current_time:
            await self.delete_session(session_id)
            raise SessionExpiredError("The document session has expired")
        return metadata

    async def delete_session(self, session_id: str) -> bool:
        session_dir = self._session_directory(session_id)
        if not session_dir.exists():
            return False
        if session_dir.is_symlink():
            raise SessionStorageError("The document session path is unsafe")
        try:
            await asyncio.to_thread(shutil.rmtree, session_dir)
        except OSError:
            raise SessionStorageError("The document session could not be removed") from None
        return True

    async def cleanup_expired_sessions(self, *, now: datetime | None = None) -> int:
        """Remove expired and stale incomplete session directories; safe to call repeatedly."""
        current_time = now or datetime.now(timezone.utc)
        try:
            children = await asyncio.to_thread(lambda: list(self.root.iterdir()))
        except OSError:
            raise SessionStorageError("Temporary document storage could not be scanned") from None

        removed = 0
        for directory in children:
            if not _SESSION_ID_PATTERN.fullmatch(directory.name) or directory.is_symlink():
                continue
            safe_dir = self._session_directory(directory.name)
            expired = False
            metadata_path = safe_dir / "session.json"
            if metadata_path.is_file():
                try:
                    metadata = DocumentMetadata.model_validate_json(
                        await asyncio.to_thread(metadata_path.read_bytes)
                    )
                    expired = metadata.session_id == directory.name and metadata.expires_at <= current_time
                except (ValueError, OSError):
                    expired = await self._directory_older_than_ttl(safe_dir, current_time)
            else:
                expired = await self._directory_older_than_ttl(safe_dir, current_time)
            if expired:
                removed += int(await self.delete_session(directory.name))
        return removed

    async def _directory_older_than_ttl(
        self, directory: Path, current_time: datetime
    ) -> bool:
        try:
            modified = datetime.fromtimestamp(
                (await asyncio.to_thread(directory.stat)).st_mtime,
                tz=timezone.utc,
            )
            return modified + timedelta(seconds=self.ttl_seconds) <= current_time
        except OSError:
            return False

    def rendered_pages_directory(self, session_id: str) -> Path:
        """Return a contained internal path for the renderer; never use user path data."""
        session_dir = self._session_directory(session_id)
        if not session_dir.is_dir():
            raise SessionNotFoundError("The document session was not found")
        rendered_dir = session_dir / "rendered"
        rendered_dir.mkdir(exist_ok=True)
        return rendered_dir

    async def read_original(self, session_id: str) -> bytes:
        metadata = await self.get_session(session_id)
        session_dir = self._session_directory(session_id)
        source = session_dir / f"original.{metadata.file_format}"
        try:
            return await asyncio.to_thread(source.read_bytes)
        except OSError:
            raise SessionStorageError("The original document is unavailable") from None

    async def read_rendered_page(self, session_id: str, page_number: int) -> bytes:
        metadata = await self.get_session(session_id)
        if page_number < 1 or page_number > metadata.page_count:
            raise SessionNotFoundError("The rendered page was not found")
        page = metadata.pages[page_number - 1]
        if page.rendered_format is None:
            raise SessionNotFoundError("The rendered page was not found")
        source = self._session_directory(session_id) / "rendered" / f"page-{page_number:04d}.png"
        try:
            return await asyncio.to_thread(source.read_bytes)
        except OSError:
            raise SessionNotFoundError("The rendered page was not found") from None

    async def _write_metadata(self, session_dir: Path, metadata: DocumentMetadata) -> None:
        target = session_dir / "session.json"
        temporary = session_dir / "session.json.tmp"
        try:
            payload = metadata.model_dump_json().encode("utf-8")
            await asyncio.to_thread(self._write_replace_file, temporary, target, payload)
        except OSError:
            raise SessionStorageError("Temporary session metadata could not be saved") from None

    @staticmethod
    def _write_new_file(path: Path, content: bytes) -> None:
        with path.open("xb") as stream:
            stream.write(content)

    @staticmethod
    def _write_replace_file(temporary: Path, target: Path, content: bytes) -> None:
        with temporary.open("wb") as stream:
            stream.write(content)
        temporary.replace(target)

    def _session_directory(self, session_id: str) -> Path:
        if not isinstance(session_id, str) or not _SESSION_ID_PATTERN.fullmatch(session_id):
            raise SessionNotFoundError("The document session was not found")
        candidate = self.root / session_id
        if candidate.is_symlink() or candidate.resolve(strict=False).parent != self.root:
            raise SessionStorageError("The document session path is unsafe")
        return candidate
