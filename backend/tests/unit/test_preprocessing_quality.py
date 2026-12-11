import cv2
import numpy as np

from app.services.preprocessing.quality import ImageQualityAssessmentService


def test_quality_metrics_flag_dark_low_contrast_blurry_and_small_images() -> None:
    assessor = ImageQualityAssessmentService(min_dimension=60)
    dark = np.zeros((24, 30), dtype=np.uint8)
    result = assessor.assess(dark)
    assert result.potentially_dark
    assert result.potentially_low_contrast
    assert result.potentially_blurry
    assert result.potentially_low_resolution
    assert result.brightness_mean == 0


def test_normal_high_detail_image_has_higher_contrast_and_sharpness() -> None:
    pixels = np.zeros((160, 200), dtype=np.uint8)
    for y in range(10, 150, 12):
        cv2.line(pixels, (8, y), (190, y), 255, 2)
    result = ImageQualityAssessmentService(min_dimension=60).assess(pixels)
    assert result.contrast_stddev > 0
    assert result.sharpness_laplacian_variance > 50
    assert not result.potentially_low_resolution


def test_blurry_image_and_large_image_dimensions_are_reported() -> None:
    sharp = np.zeros((800, 1000), dtype=np.uint8)
    sharp[::4, :] = 255
    blurry = cv2.GaussianBlur(sharp, (31, 31), 8)
    assessor = ImageQualityAssessmentService(min_dimension=100)
    sharp_result = assessor.assess(sharp)
    blurry_result = assessor.assess(blurry)
    assert not sharp_result.potentially_low_resolution
    assert blurry_result.potentially_blurry
    assert blurry_result.sharpness_laplacian_variance < sharp_result.sharpness_laplacian_variance


def test_noisy_image_is_flagged_by_noise_estimate() -> None:
    rng = np.random.default_rng(14)
    pixels = rng.integers(0, 256, (100, 100), dtype=np.uint8)
    result = ImageQualityAssessmentService(noise_threshold=10).assess(pixels)
    assert result.potentially_noisy
