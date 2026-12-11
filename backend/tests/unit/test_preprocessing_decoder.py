import pytest

from app.services.preprocessing.decoder import ImageDecoder
from app.services.preprocessing.exceptions import ImageDecodeError
from tests.fixtures.document_factory import make_image
from io import BytesIO

from PIL import Image


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_decoder_accepts_supported_image_bytes(fmt: str) -> None:
    decoded = ImageDecoder().decode(make_image(fmt, (40, 25)))
    assert decoded.metadata.format == fmt
    assert (decoded.metadata.dimensions.width, decoded.metadata.dimensions.height) == (40, 25)
    assert decoded.pixels.shape == (25, 40, 3)


def test_decoder_rejects_empty_corrupt_and_unsupported_images() -> None:
    decoder = ImageDecoder()
    for content in (b"", b"\x89PNG\r\n\x1a\ninvalid", b"GIF89a"):
        with pytest.raises(ImageDecodeError):
            decoder.decode(content)


def test_decoder_enforces_pixel_limit() -> None:
    with pytest.raises(ImageDecodeError, match="pixel limit"):
        ImageDecoder(max_pixels=100).decode(make_image("PNG", (20, 20)))


def test_decoder_corrects_exif_orientation_and_preserves_source_dimensions() -> None:
    image = Image.new("RGB", (20, 10), "white")
    exif = Image.Exif()
    exif[274] = 6
    stream = BytesIO()
    image.save(stream, format="JPEG", exif=exif)
    decoded = ImageDecoder().decode(stream.getvalue())
    assert decoded.metadata.orientation_corrected
    assert decoded.metadata.exif_orientation == 6
    assert (decoded.metadata.dimensions.width, decoded.metadata.dimensions.height) == (20, 10)
    assert decoded.pixels.shape[:2] == (20, 10)
