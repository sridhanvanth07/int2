"""Typed metadata and result models for local image preprocessing."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ImageDimensions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    width: int = Field(gt=0)
    height: int = Field(gt=0)


class ImageQuality(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimensions: ImageDimensions
    megapixels: float = Field(ge=0)
    brightness_mean: float = Field(ge=0, le=255)
    contrast_stddev: float = Field(ge=0, le=127.5)
    sharpness_laplacian_variance: float = Field(ge=0)
    noise_estimate: float = Field(ge=0)
    potentially_dark: bool
    potentially_low_contrast: bool
    potentially_blurry: bool
    potentially_low_resolution: bool
    potentially_noisy: bool
    warnings: list[str] = Field(default_factory=list)


class OriginalImageMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimensions: ImageDimensions
    format: Literal["JPEG", "PNG"]
    exif_orientation: int | None = None
    orientation_corrected: bool
    alpha_composited: bool


class ProcessedImageMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimensions: ImageDimensions
    format: Literal["PNG"] = "PNG"
    color_mode: Literal["L", "RGB"]


class PreprocessingResult(BaseModel):
    """Processed raster held in memory with auditable operation metadata."""

    model_config = ConfigDict(extra="forbid")

    image_bytes: bytes
    original: OriginalImageMetadata
    processed: ProcessedImageMetadata
    original_quality: ImageQuality
    processed_quality: ImageQuality
    operations_applied: list[str]
    warnings: list[str] = Field(default_factory=list)
    session_id: str | None = None
    page_number: int | None = Field(default=None, ge=1)
