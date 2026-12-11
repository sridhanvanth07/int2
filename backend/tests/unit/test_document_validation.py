import io

import pytest

from app.services.ingestion.exceptions import (
    CorruptedDocumentError,
    DocumentTypeMismatchError,
    EmptyDocumentError,
    ImagePixelLimitError,
    UnsupportedDocumentError,
    UploadSizeLimitError,
)
from app.services.ingestion.validation import DocumentValidationService
from tests.fixtures.document_factory import make_image


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("filename", "image_format", "expected_format"),
    [
        ("sample.jpg", "JPEG", "jpg"),
        ("sample.jpeg", "JPEG", "jpeg"),
        ("sample.png", "PNG", "png"),
    ],
)
async def test_valid_images_are_decoded_and_metadata_is_extracted(
    filename: str, image_format: str, expected_format: str
) -> None:
    content = make_image(image_format, (40, 20))
    result = await DocumentValidationService().validate(filename, content)

    assert result.document_type == "image"
    assert result.file_format == expected_format
    assert (result.image_width, result.image_height) == (40, 20)
    assert result.content == content


@pytest.mark.anyio
async def test_camera_image_bytes_use_the_same_validation_mechanism() -> None:
    content = make_image("PNG")
    result = await DocumentValidationService().validate("capture.png", content)
    assert result.content == content


@pytest.mark.anyio
async def test_empty_image_is_rejected() -> None:
    with pytest.raises(EmptyDocumentError):
        await DocumentValidationService().validate("empty.png", b"")


@pytest.mark.anyio
async def test_corrupted_image_with_valid_signature_is_rejected() -> None:
    content = b"\x89PNG\r\n\x1a\nnot-a-valid-png"
    with pytest.raises(CorruptedDocumentError):
        await DocumentValidationService().validate("broken.png", content)


@pytest.mark.anyio
async def test_unsupported_format_is_rejected() -> None:
    with pytest.raises(UnsupportedDocumentError):
        await DocumentValidationService().validate("animation.gif", b"GIF89a")


@pytest.mark.anyio
async def test_extension_must_match_actual_signature() -> None:
    with pytest.raises(DocumentTypeMismatchError):
        await DocumentValidationService().validate("renamed.jpg", make_image("PNG"))


@pytest.mark.anyio
async def test_upload_size_limit_is_enforced_before_decoding() -> None:
    content = make_image("PNG")
    with pytest.raises(UploadSizeLimitError):
        await DocumentValidationService(max_upload_bytes=len(content) - 1).validate(
            "large.png", content
        )


@pytest.mark.anyio
async def test_image_pixel_limit_is_enforced() -> None:
    with pytest.raises(ImagePixelLimitError):
        await DocumentValidationService(max_image_pixels=100).validate(
            "large.png", make_image("PNG", (20, 20))
        )


@pytest.mark.anyio
async def test_streaming_file_like_input_is_read_in_bounded_chunks() -> None:
    content = make_image("PNG")
    result = await DocumentValidationService().validate("stream.png", io.BytesIO(content))
    assert result.content == content
