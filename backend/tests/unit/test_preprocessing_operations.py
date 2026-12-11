import cv2
import numpy as np

from app.services.preprocessing.operations import (
    adaptive_threshold,
    deskew,
    enhance_contrast,
    global_threshold,
    reduce_noise,
    resize_image,
    to_grayscale,
)


def test_grayscale_conversion_is_independent_and_deterministic() -> None:
    color = np.zeros((8, 10, 3), dtype=np.uint8)
    color[:, :, 2] = 255
    gray = to_grayscale(color)
    assert gray.shape == (8, 10)
    assert gray.dtype == np.uint8
    assert gray[0, 0] > 50


def test_noise_reduction_and_contrast_enhancement_return_valid_gray_images() -> None:
    rng = np.random.default_rng(1)
    gray = np.full((80, 80), 120, dtype=np.uint8)
    gray[20:60, 20:60] = 130
    noisy = np.clip(gray.astype(np.int16) + rng.integers(-15, 16, gray.shape), 0, 255).astype(np.uint8)
    denoised = reduce_noise(noisy)
    enhanced = enhance_contrast(gray)
    assert denoised.shape == gray.shape and denoised.dtype == np.uint8
    assert enhanced.shape == gray.shape and enhanced.dtype == np.uint8


def test_global_and_adaptive_thresholding_produce_binary_outputs() -> None:
    gray = np.tile(np.arange(64, dtype=np.uint8), (64, 1))
    for output in (global_threshold(gray), adaptive_threshold(gray)):
        assert set(np.unique(output)).issubset({0, 255})


def test_resize_preserves_aspect_ratio_and_does_not_enlarge_small_images() -> None:
    large = np.zeros((100, 200, 3), dtype=np.uint8)
    resized = resize_image(large, 100)
    assert resized.shape[:2] == (50, 100)
    small = np.zeros((12, 20), dtype=np.uint8)
    assert resize_image(small, 100).shape == small.shape


def test_deskew_corrects_known_small_rotation_and_ignores_clean_image() -> None:
    base = np.full((320, 480), 255, dtype=np.uint8)
    for y in range(50, 280, 28):
        cv2.line(base, (30, y), (445, y), 0, 3)
    matrix = cv2.getRotationMatrix2D((240, 160), -2.5, 1.0)
    tilted = cv2.warpAffine(base, matrix, (480, 320), borderValue=255)
    correction = deskew(tilted)
    assert correction.corrected
    assert correction.estimated_angle_degrees is not None
    assert abs(abs(correction.estimated_angle_degrees) - 2.5) < 1.0
    clean = deskew(base)
    assert not clean.corrected
