"""Individually testable OpenCV image-preparation operations."""

from dataclasses import dataclass

import cv2
import numpy as np


def to_grayscale(pixels: np.ndarray) -> np.ndarray:
    """Return an 8-bit grayscale raster from grayscale, BGR, or BGRA input."""
    if pixels.ndim == 2:
        return pixels.copy()
    if pixels.ndim != 3:
        raise ValueError("Expected a 2D or 3D image")
    if pixels.shape[2] == 3:
        return cv2.cvtColor(pixels, cv2.COLOR_BGR2GRAY)
    if pixels.shape[2] == 4:
        return cv2.cvtColor(pixels, cv2.COLOR_BGRA2GRAY)
    raise ValueError("Unsupported image channel count")


def resize_image(pixels: np.ndarray, max_dimension: int) -> np.ndarray:
    """Downscale to a maximum edge while preserving aspect ratio; never upscale."""
    if max_dimension <= 0:
        raise ValueError("max_dimension must be positive")
    height, width = pixels.shape[:2]
    largest_edge = max(width, height)
    if largest_edge <= max_dimension:
        return pixels.copy()
    scale = max_dimension / largest_edge
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return cv2.resize(pixels, size, interpolation=cv2.INTER_AREA)


def reduce_noise(gray: np.ndarray, *, strength: int = 7) -> np.ndarray:
    """Apply restrained non-local means denoising to an 8-bit gray image."""
    if gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("Denoising requires an 8-bit grayscale image")
    if strength < 1 or strength > 12:
        raise ValueError("strength must be between 1 and 12")
    return cv2.fastNlMeansDenoising(gray, None, h=strength, templateWindowSize=7, searchWindowSize=21)


def enhance_contrast(gray: np.ndarray, *, clip_limit: float = 2.0) -> np.ndarray:
    """Enhance local grayscale contrast using conservative CLAHE."""
    if gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("Contrast enhancement requires an 8-bit grayscale image")
    if clip_limit <= 0 or clip_limit > 4:
        raise ValueError("clip_limit must be greater than 0 and no more than 4")
    return cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8)).apply(gray)


def global_threshold(gray: np.ndarray, *, threshold: int | None = None) -> np.ndarray:
    """Apply a fixed global threshold, or Otsu's data-derived global threshold."""
    _validate_gray(gray)
    if threshold is None:
        _, result = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    else:
        if threshold < 0 or threshold > 255:
            raise ValueError("threshold must be between 0 and 255")
        _, result = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)
    return result


def adaptive_threshold(gray: np.ndarray, *, block_size: int = 31, constant: int = 10) -> np.ndarray:
    """Apply Gaussian adaptive thresholding for uneven illumination."""
    _validate_gray(gray)
    if block_size < 3 or block_size % 2 == 0:
        raise ValueError("block_size must be an odd integer of at least 3")
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block_size, constant
    )


@dataclass(frozen=True)
class DeskewResult:
    image: np.ndarray
    estimated_angle_degrees: float | None
    corrected: bool


def deskew(
    gray: np.ndarray,
    *,
    min_angle_degrees: float = 0.5,
    max_angle_degrees: float = 7.0,
) -> DeskewResult:
    """Detect dominant near-horizontal line tilt and rotate only a modest skew."""
    _validate_gray(gray)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    min_line_length = max(20, min(gray.shape) // 12)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180,
        threshold=max(20, min_line_length // 2),
        minLineLength=min_line_length,
        maxLineGap=max(5, min_line_length // 4),
    )
    if lines is None:
        return DeskewResult(gray.copy(), None, False)
    angles: list[float] = []
    for line in lines[:, 0]:
        x1, y1, x2, y2 = (int(value) for value in line)
        length = float(np.hypot(x2 - x1, y2 - y1))
        angle = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
        if length >= min_line_length and abs(angle) <= max_angle_degrees + 3:
            angles.extend([angle] * max(1, round(length / min_line_length)))
    if not angles:
        return DeskewResult(gray.copy(), None, False)
    estimate = float(np.median(angles))
    if abs(estimate) < min_angle_degrees or abs(estimate) > max_angle_degrees:
        return DeskewResult(gray.copy(), estimate, False)
    height, width = gray.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), estimate, 1.0)
    rotated = cv2.warpAffine(
        gray,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )
    return DeskewResult(rotated, estimate, True)


def _validate_gray(gray: np.ndarray) -> None:
    if gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("Operation requires an 8-bit grayscale image")
