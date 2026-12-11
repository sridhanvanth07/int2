from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.services.ingestion.service import DocumentIngestionService
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.preprocessing import operations
from app.services.preprocessing.exceptions import ImageProcessingError
from app.services.preprocessing.pipeline import ImagePreprocessingPipeline, PreprocessingOptions
from tests.fixtures.document_factory import make_image, make_pdf


def _text_like_image(size: tuple[int, int] = (640, 400), color: int = 240) -> bytes:
    image = Image.new("L", size, color)
    pixels = np.asarray(image).copy()
    pixels[40::35, 30:-30] = 20
    output = BytesIO()
    Image.fromarray(pixels).save(output, format="PNG")
    return output.getvalue()


def test_pipeline_processes_normal_image_and_preserves_original_bytes() -> None:
    original = _text_like_image()
    result = ImagePreprocessingPipeline().preprocess(original)
    with Image.open(BytesIO(result.image_bytes)) as processed:
        assert processed.format == "PNG"
        assert processed.mode == "L"
        assert processed.size == (640, 400)
    assert result.original.format == "PNG"
    assert result.processed.color_mode == "L"
    assert "grayscale" in result.operations_applied
    assert original == _text_like_image()


def test_pipeline_resizes_large_images_without_upscaling_small_images() -> None:
    pipeline = ImagePreprocessingPipeline()
    large = pipeline.preprocess(make_image("JPEG", (800, 400)), options=PreprocessingOptions(max_dimension=300))
    assert (large.processed.dimensions.width, large.processed.dimensions.height) == (300, 150)
    assert "resize_down" in large.operations_applied
    small = pipeline.preprocess(make_image("PNG", (40, 20)))
    assert (small.processed.dimensions.width, small.processed.dimensions.height) == (40, 20)
    assert "resize_down" not in small.operations_applied


def test_pipeline_reports_quality_guided_contrast_denoise_and_skips() -> None:
    uniform = Image.new("L", (120, 120), 112)
    stream = BytesIO()
    uniform.save(stream, format="PNG")
    result = ImagePreprocessingPipeline().preprocess(stream.getvalue())
    assert "contrast_enhancement_clahe" in result.operations_applied
    assert any("Noise reduction skipped" in warning for warning in result.warnings)
    assert result.original_quality.potentially_low_contrast


def test_pipeline_supports_optional_thresholding_choices() -> None:
    content = _text_like_image()
    pipeline = ImagePreprocessingPipeline()
    global_result = pipeline.preprocess(content, options=PreprocessingOptions(thresholding="global"))
    adaptive_result = pipeline.preprocess(content, options=PreprocessingOptions(thresholding="adaptive"))
    assert "global_threshold_otsu" in global_result.operations_applied
    assert "adaptive_threshold_gaussian" in adaptive_result.operations_applied
    for result in (global_result, adaptive_result):
        with Image.open(BytesIO(result.image_bytes)) as image:
            assert set(np.asarray(image).ravel()).issubset({0, 255})


def test_pipeline_reports_deskew_for_tilted_image() -> None:
    image = Image.new("L", (480, 320), 255)
    import cv2
    import numpy as np

    source = np.asarray(image).copy()
    for y in range(50, 280, 28):
        cv2.line(source, (30, y), (445, y), 0, 3)
    rotation = cv2.getRotationMatrix2D((240, 160), -2.5, 1.0)
    tilted = cv2.warpAffine(source, rotation, (480, 320), borderValue=255)
    stream = BytesIO()
    Image.fromarray(tilted).save(stream, format="PNG")
    result = ImagePreprocessingPipeline().preprocess(stream.getvalue())
    assert "deskew" in result.operations_applied


@pytest.mark.anyio
async def test_pdf_rendered_page_is_preprocessed_with_session_and_page_association(tmp_path: Path) -> None:
    store = TemporaryDocumentSessionStore(tmp_path / "sessions", ttl_seconds=60)
    metadata = await DocumentIngestionService(session_store=store).ingest("sample.pdf", make_pdf([(200, 300)]))
    result = await ImagePreprocessingPipeline(session_store=store).preprocess_session_page(
        metadata.session_id, 1
    )
    original_page_bytes = await store.read_rendered_page(metadata.session_id, 1)
    assert result.session_id == metadata.session_id
    assert result.page_number == 1
    assert result.original.format == "PNG"
    assert result.processed.dimensions.width > 0
    assert await store.read_rendered_page(metadata.session_id, 1) == original_page_bytes
    assert len(list((tmp_path / "sessions" / metadata.session_id / "rendered").iterdir())) == 1


def test_pipeline_does_not_return_success_when_an_operation_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_pixels):
        raise ValueError("synthetic failure")

    monkeypatch.setattr(operations, "to_grayscale", fail)
    with pytest.raises(ImageProcessingError, match="preprocessing failed"):
        ImagePreprocessingPipeline().preprocess(make_image("PNG"))
