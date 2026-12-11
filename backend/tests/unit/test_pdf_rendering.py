from pathlib import Path

import pytest
from PIL import Image

from app.services.ingestion.exceptions import PDFRenderingError
from app.services.pdf_rendering.inspection import PDFInspectionService
from app.services.pdf_rendering.renderer import PDFRenderingService
from tests.fixtures.document_factory import make_pdf


@pytest.mark.anyio
async def test_all_pdf_pages_render_to_ordered_pngs_with_dimensions(tmp_path: Path) -> None:
    content = make_pdf([(200, 300), (400, 500), (600, 700)])
    inspection = await PDFInspectionService().inspect(content)
    output_dir = tmp_path / "rendered"

    pages = await PDFRenderingService(dpi=72).render(content, output_dir, inspection)

    assert [page.page_number for page in pages] == [1, 2, 3]
    assert [page.rendered_format for page in pages] == ["png", "png", "png"]
    assert [
        (page.rendered_width_pixels, page.rendered_height_pixels) for page in pages
    ] == [(200, 300), (400, 500), (600, 700)]
    assert sorted(path.name for path in output_dir.iterdir()) == [
        "page-0001.png",
        "page-0002.png",
        "page-0003.png",
    ]
    with Image.open(output_dir / "page-0002.png") as image:
        assert image.size == (400, 500)


@pytest.mark.anyio
async def test_rendering_failure_does_not_silently_skip_a_page(tmp_path: Path) -> None:
    class FailingRenderer(PDFRenderingService):
        def _render_page(self, page, output_path, matrix):
            if output_path.name == "page-0002.png":
                raise RuntimeError("synthetic render failure")
            return super()._render_page(page, output_path, matrix)

    content = make_pdf([(200, 300), (400, 500), (600, 700)])
    inspection = await PDFInspectionService().inspect(content)
    output_dir = tmp_path / "rendered"

    with pytest.raises(PDFRenderingError):
        await FailingRenderer(dpi=72).render(content, output_dir, inspection)

    assert list(output_dir.iterdir()) == []


@pytest.mark.anyio
async def test_extremely_large_page_is_rejected_before_render_allocation(
    tmp_path: Path,
) -> None:
    content = make_pdf([(10_000, 10_000)])
    inspection = await PDFInspectionService().inspect(content)
    with pytest.raises(PDFRenderingError, match="pixel limit"):
        await PDFRenderingService(dpi=72).render(content, tmp_path / "large", inspection)
