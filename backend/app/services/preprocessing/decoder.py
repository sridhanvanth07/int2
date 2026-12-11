"""Decode supported image bytes into a consistent OpenCV BGR raster."""

from dataclasses import dataclass
from io import BytesIO
import warnings

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings
from app.schemas.preprocessing import ImageDimensions, OriginalImageMetadata
from app.services.preprocessing.exceptions import ImageDecodeError


@dataclass(frozen=True)
class DecodedImage:
    """Decoded uint8 BGR pixels and metadata about the source file."""

    pixels: np.ndarray
    metadata: OriginalImageMetadata


class ImageDecoder:
    """Decode JPG/JPEG/PNG bytes with EXIF orientation and decompression limits."""

    def __init__(self, *, max_pixels: int | None = None) -> None:
        self.max_pixels = settings.document_max_image_pixels if max_pixels is None else max_pixels
        if self.max_pixels <= 0:
            raise ValueError("max_pixels must be positive")

    def decode(self, image_bytes: bytes) -> DecodedImage:
        if not isinstance(image_bytes, bytes) or not image_bytes:
            raise ImageDecodeError("Image input is empty or invalid")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(image_bytes)) as source:
                    image_format = (source.format or "").upper()
                    if image_format not in {"JPEG", "PNG"}:
                        raise ImageDecodeError("Only JPG, JPEG, and PNG images are supported")
                    original_size = source.size
                    if min(original_size) <= 0 or original_size[0] * original_size[1] > self.max_pixels:
                        raise ImageDecodeError("Image dimensions exceed the configured pixel limit")
                    try:
                        exif_orientation = source.getexif().get(274)
                    except (OSError, ValueError):
                        exif_orientation = None
                    transposed = ImageOps.exif_transpose(source)
                    orientation_corrected = transposed.size != original_size or exif_orientation not in (
                        None,
                        1,
                    )
                    alpha_composited = "A" in transposed.getbands() or "transparency" in transposed.info
                    if alpha_composited:
                        rgba = transposed.convert("RGBA")
                        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                        rgb = Image.alpha_composite(background, rgba).convert("RGB")
                    else:
                        rgb = transposed.convert("RGB")
                    rgb.load()
                    pixels = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
        except ImageDecodeError:
            raise
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
            cv2.error,
        ):
            raise ImageDecodeError("The image could not be decoded safely") from None

        metadata = OriginalImageMetadata(
            dimensions=ImageDimensions(width=original_size[0], height=original_size[1]),
            format=image_format,  # type: ignore[arg-type]
            exif_orientation=exif_orientation,
            orientation_corrected=orientation_corrected,
            alpha_composited=alpha_composited,
        )
        return DecodedImage(pixels=pixels, metadata=metadata)
