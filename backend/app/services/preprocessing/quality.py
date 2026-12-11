"""Deterministic, advisory image-quality measurements and thresholds."""

import cv2
import numpy as np

from app.core.config import settings
from app.schemas.preprocessing import ImageDimensions, ImageQuality
from app.services.preprocessing.exceptions import ImageProcessingError


class ImageQualityAssessmentService:
    """Measure luminance, contrast, sharpness, noise, and basic resolution."""

    def __init__(
        self,
        *,
        dark_threshold: float | None = None,
        low_contrast_threshold: float | None = None,
        blur_threshold: float | None = None,
        noise_threshold: float | None = None,
        min_dimension: int | None = None,
    ) -> None:
        self.dark_threshold = settings.preprocessing_dark_threshold if dark_threshold is None else dark_threshold
        self.low_contrast_threshold = (
            settings.preprocessing_low_contrast_threshold
            if low_contrast_threshold is None
            else low_contrast_threshold
        )
        self.blur_threshold = settings.preprocessing_blur_threshold if blur_threshold is None else blur_threshold
        self.noise_threshold = settings.preprocessing_noise_threshold if noise_threshold is None else noise_threshold
        self.min_dimension = settings.preprocessing_min_dimension if min_dimension is None else min_dimension

    def assess(self, pixels: np.ndarray) -> ImageQuality:
        if not isinstance(pixels, np.ndarray) or pixels.size == 0:
            raise ImageProcessingError("Image quality could not be assessed")
        try:
            gray = self._gray(pixels)
            height, width = gray.shape
            brightness = float(np.mean(gray))
            contrast = float(np.std(gray))
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            blurred = cv2.GaussianBlur(gray, (3, 3), 0)
            noise = float(np.median(np.abs(gray.astype(np.float32) - blurred.astype(np.float32))))
        except (cv2.error, ValueError, TypeError):
            raise ImageProcessingError("Image quality could not be assessed") from None

        flags = {
            "potentially_dark": brightness < self.dark_threshold,
            "potentially_low_contrast": contrast < self.low_contrast_threshold,
            "potentially_blurry": sharpness < self.blur_threshold,
            "potentially_low_resolution": min(width, height) < self.min_dimension,
            "potentially_noisy": noise >= self.noise_threshold,
        }
        warning_text = {
            "potentially_dark": "Image is potentially dark.",
            "potentially_low_contrast": "Image has potentially low contrast.",
            "potentially_blurry": "Image is potentially blurry.",
            "potentially_low_resolution": "Image dimensions are below the suggested OCR size.",
            "potentially_noisy": "Image may contain visible noise.",
        }
        return ImageQuality(
            dimensions=ImageDimensions(width=width, height=height),
            megapixels=round(width * height / 1_000_000, 4),
            brightness_mean=round(brightness, 3),
            contrast_stddev=round(contrast, 3),
            sharpness_laplacian_variance=round(sharpness, 3),
            noise_estimate=round(noise, 3),
            **flags,
            warnings=[warning_text[key] for key, value in flags.items() if value],
        )

    @staticmethod
    def _gray(pixels: np.ndarray) -> np.ndarray:
        if pixels.ndim == 2:
            return pixels
        if pixels.ndim != 3:
            raise ValueError("Expected a 2D or 3D image")
        if pixels.shape[2] == 3:
            return cv2.cvtColor(pixels, cv2.COLOR_BGR2GRAY)
        if pixels.shape[2] == 4:
            return cv2.cvtColor(pixels, cv2.COLOR_BGRA2GRAY)
        raise ValueError("Unsupported channel count")
