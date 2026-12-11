"""Bounded input reading and content-based image/document validation."""

import asyncio
import inspect
import io
import warnings
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Any

from PIL import Image, UnidentifiedImageError

from app.core.config import settings
from app.services.ingestion.exceptions import (
    CorruptedDocumentError,
    DocumentTypeMismatchError,
    EmptyDocumentError,
    ImagePixelLimitError,
    UnsupportedDocumentError,
    UnsafeFilenameError,
    UploadSizeLimitError,
)

_CHUNK_SIZE = 64 * 1024
_IMAGE_SIGNATURES = {
    "jpeg": b"\xff\xd8\xff",
    "png": b"\x89PNG\r\n\x1a\n",
}


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated bytes and non-sensitive structural information for ingestion."""

    content: bytes
    original_filename: str
    document_type: str
    file_format: str
    file_size_bytes: int
    image_width: int | None = None
    image_height: int | None = None


class DocumentValidationService:
    """Validate a supported extension, signature, and decodable image content."""

    def __init__(
        self,
        *,
        max_upload_bytes: int | None = None,
        max_image_pixels: int | None = None,
    ) -> None:
        self.max_upload_bytes = (
            settings.document_max_upload_bytes
            if max_upload_bytes is None
            else max_upload_bytes
        )
        self.max_image_pixels = (
            settings.document_max_image_pixels
            if max_image_pixels is None
            else max_image_pixels
        )
        if self.max_upload_bytes <= 0 or self.max_image_pixels <= 0:
            raise ValueError("document validation limits must be positive")

    async def validate(self, filename: str, source: Any) -> ValidatedUpload:
        safe_name = self._safe_basename(filename)
        extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
        if extension not in {"jpg", "jpeg", "png", "pdf"}:
            raise UnsupportedDocumentError("Only JPG, JPEG, PNG, and PDF files are supported")

        content = await self._read_limited(source)
        if not content:
            raise EmptyDocumentError("The uploaded file is empty")

        actual_format = self._detect_format(content)
        expected_format = "jpeg" if extension in {"jpg", "jpeg"} else extension
        if actual_format != expected_format:
            raise DocumentTypeMismatchError(
                "The filename extension does not match the file content"
            )

        if actual_format == "pdf":
            return ValidatedUpload(
                content=content,
                original_filename=safe_name,
                document_type="pdf",
                file_format=extension,
                file_size_bytes=len(content),
            )

        width, height = self._inspect_image(content, actual_format)
        return ValidatedUpload(
            content=content,
            original_filename=safe_name,
            document_type="image",
            file_format=extension,
            file_size_bytes=len(content),
            image_width=width,
            image_height=height,
        )

    async def _read_limited(self, source: Any) -> bytes:
        if isinstance(source, bytes):
            if len(source) > self.max_upload_bytes:
                raise UploadSizeLimitError("The uploaded file exceeds the configured size limit")
            return source
        if isinstance(source, (bytearray, memoryview)):
            content = bytes(source)
            if len(content) > self.max_upload_bytes:
                raise UploadSizeLimitError("The uploaded file exceeds the configured size limit")
            return content

        read = getattr(source, "read", None)
        if not callable(read):
            raise UnsupportedDocumentError("The upload source must provide readable bytes")

        content = bytearray()
        while True:
            if inspect.iscoroutinefunction(read):
                chunk = await read(_CHUNK_SIZE)
            else:
                chunk = await asyncio.to_thread(read, _CHUNK_SIZE)
                if inspect.isawaitable(chunk):
                    chunk = await chunk
            if not isinstance(chunk, (bytes, bytearray, memoryview)):
                raise UnsupportedDocumentError("The upload source did not return bytes")
            if not chunk:
                break
            content.extend(chunk)
            if len(content) > self.max_upload_bytes:
                raise UploadSizeLimitError("The uploaded file exceeds the configured size limit")
        return bytes(content)

    @staticmethod
    def _safe_basename(filename: str) -> str:
        if not isinstance(filename, str) or not filename or "\x00" in filename:
            raise UnsafeFilenameError("A safe filename is required")
        if any(ord(character) < 32 for character in filename):
            raise UnsafeFilenameError("The filename contains unsafe control characters")
        if (
            filename in {".", ".."}
            or "/" in filename
            or "\\" in filename
            or PureWindowsPath(filename).name != filename
        ):
            raise UnsafeFilenameError("Path components are not allowed in filenames")
        return filename

    @staticmethod
    def _detect_format(content: bytes) -> str:
        if content.startswith(_IMAGE_SIGNATURES["jpeg"]):
            return "jpeg"
        if content.startswith(_IMAGE_SIGNATURES["png"]):
            return "png"
        if content[:1024].find(b"%PDF-") >= 0:
            return "pdf"
        raise UnsupportedDocumentError("The file content is not a supported image or PDF")

    def _inspect_image(self, content: bytes, expected_format: str) -> tuple[int, int]:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as image:
                    image.verify()
                with Image.open(io.BytesIO(content)) as image:
                    actual_format = (image.format or "").lower()
                    if actual_format != expected_format:
                        raise DocumentTypeMismatchError(
                            "The decoded image format does not match its signature"
                        )
                    width, height = image.size
                    if width <= 0 or height <= 0:
                        raise CorruptedDocumentError("The image dimensions are invalid")
                    if width * height > self.max_image_pixels:
                        raise ImagePixelLimitError(
                            "The image dimensions exceed the configured pixel limit"
                        )
                    image.load()
        except DocumentTypeMismatchError:
            raise
        except (CorruptedDocumentError, ImagePixelLimitError):
            raise
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            raise CorruptedDocumentError("The image file could not be decoded safely") from None
        return width, height
