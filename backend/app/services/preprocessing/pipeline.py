"""Quality-guided, local image preprocessing with in-memory output."""

from io import BytesIO
from typing import Literal

import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.schemas.preprocessing import (
    ImageDimensions,
    PreprocessingResult,
    ProcessedImageMetadata,
)
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.preprocessing import operations
from app.services.preprocessing.decoder import ImageDecoder
from app.services.preprocessing.exceptions import ImageProcessingError
from app.services.preprocessing.quality import ImageQualityAssessmentService


class PreprocessingOptions(BaseModel):
    """Explicit per-call choices; thresholding stays off unless requested."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_dimension: int = Field(default_factory=lambda: settings.preprocessing_max_dimension, gt=0)
    denoise_when_noisy: bool = True
    enhance_when_low_contrast: bool = True
    deskew: bool = True
    thresholding: Literal["none", "global", "adaptive"] = "none"


class ImagePreprocessingPipeline:
    """Decode, assess, and prepare an image without modifying its source bytes."""

    def __init__(
        self,
        *,
        decoder: ImageDecoder | None = None,
        quality_assessor: ImageQualityAssessmentService | None = None,
        session_store: TemporaryDocumentSessionStore | None = None,
    ) -> None:
        self.decoder = decoder or ImageDecoder()
        self.quality_assessor = quality_assessor or ImageQualityAssessmentService()
        self.session_store = session_store

    def preprocess(
        self,
        image_bytes: bytes,
        *,
        options: PreprocessingOptions | None = None,
        session_id: str | None = None,
        page_number: int | None = None,
    ) -> PreprocessingResult:
        """Process a validated upload or raster page entirely in memory."""
        choices = options or PreprocessingOptions()
        decoded = self.decoder.decode(image_bytes)
        source = decoded.pixels
        try:
            original_quality = self.quality_assessor.assess(source)
            pixels = source.copy()
            operations_applied: list[str] = []
            warnings: list[str] = []

            if max(pixels.shape[:2]) > choices.max_dimension:
                pixels = operations.resize_image(pixels, choices.max_dimension)
                operations_applied.append("resize_down")

            pixels = operations.to_grayscale(pixels)
            operations_applied.append("grayscale")

            # Denoising and contrast enhancement use source quality signals, not a fixed sequence.
            if choices.denoise_when_noisy and original_quality.potentially_noisy:
                pixels = operations.reduce_noise(self._ensure_gray(pixels))
                operations_applied.append("noise_reduction")
            else:
                warnings.append("Noise reduction skipped: no elevated noise was detected or it was disabled.")

            if choices.enhance_when_low_contrast and original_quality.potentially_low_contrast:
                pixels = operations.enhance_contrast(self._ensure_gray(pixels))
                operations_applied.append("contrast_enhancement_clahe")
            else:
                warnings.append("Contrast enhancement skipped: low contrast was not detected or it was disabled.")

            if choices.deskew:
                deskew_result = operations.deskew(
                    self._ensure_gray(pixels),
                    min_angle_degrees=settings.preprocessing_deskew_min_angle,
                    max_angle_degrees=settings.preprocessing_deskew_max_angle,
                )
                if deskew_result.corrected:
                    pixels = deskew_result.image
                    operations_applied.append("deskew")
                    warnings.append(
                        f"Deskew correction applied at an estimated {deskew_result.estimated_angle_degrees:.2f} degrees."
                    )
                elif deskew_result.estimated_angle_degrees is None:
                    warnings.append("Deskew skipped: no reliable near-horizontal lines were detected.")
                else:
                    warnings.append(
                        "Deskew skipped: estimated skew was outside the configured correction range."
                    )
            else:
                warnings.append("Deskew skipped: disabled by preprocessing options.")

            if choices.thresholding == "global":
                pixels = operations.global_threshold(self._ensure_gray(pixels))
                operations_applied.append("global_threshold_otsu")
            elif choices.thresholding == "adaptive":
                pixels = operations.adaptive_threshold(self._ensure_gray(pixels))
                operations_applied.append("adaptive_threshold_gaussian")

            gray_output = self._ensure_gray(pixels)
            output = BytesIO()
            Image.fromarray(gray_output, mode="L").save(output, format="PNG", optimize=True)
            output_bytes = output.getvalue()
            processed_quality = self.quality_assessor.assess(gray_output)
        except ImageProcessingError:
            raise
        except (cv2.error, OSError, ValueError, TypeError):
            raise ImageProcessingError(
                f"Image preprocessing failed during {operations_applied[-1] if 'operations_applied' in locals() and operations_applied else 'processing'}"
            ) from None

        height, width = gray_output.shape
        return PreprocessingResult(
            image_bytes=output_bytes,
            original=decoded.metadata,
            processed=ProcessedImageMetadata(
                dimensions=ImageDimensions(width=width, height=height),
                color_mode="L",
            ),
            original_quality=original_quality,
            processed_quality=processed_quality,
            operations_applied=operations_applied,
            warnings=warnings,
            session_id=session_id,
            page_number=page_number,
        )

    async def preprocess_session_page(
        self,
        session_id: str,
        page_number: int,
        *,
        options: PreprocessingOptions | None = None,
    ) -> PreprocessingResult:
        """Preprocess a rendered Phase 4 PDF page without saving a new copy."""
        store = self.session_store or TemporaryDocumentSessionStore()
        page_bytes = await store.read_rendered_page(session_id, page_number)
        result = self.preprocess(
            page_bytes,
            options=options,
            session_id=session_id,
            page_number=page_number,
        )
        return result

    @staticmethod
    def _ensure_gray(pixels: np.ndarray) -> np.ndarray:
        return operations.to_grayscale(pixels) if pixels.ndim == 3 else pixels
