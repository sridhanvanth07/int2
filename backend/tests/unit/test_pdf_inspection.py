import pytest

from app.services.ingestion.exceptions import (
    CorruptedDocumentError,
    EmptyDocumentError,
    EncryptedPDFError,
    PDFPageLimitError,
)
from app.services.ingestion.validation import DocumentValidationService
from app.services.pdf_rendering.inspection import PDFInspectionService
from tests.fixtures.document_factory import make_pdf


@pytest.mark.anyio
async def test_valid_single_page_pdf_is_inspected() -> None:
    content = make_pdf([(240, 360)])
    validated = await DocumentValidationService().validate("one.pdf", content)
    inspection = await PDFInspectionService().inspect(validated.content)

    assert inspection.page_count == 1
    assert (inspection.pages[0].width_points, inspection.pages[0].height_points) == (
        240,
        360,
    )


@pytest.mark.anyio
async def test_valid_multi_page_pdf_preserves_page_order_and_dimensions() -> None:
    content = make_pdf([(200, 300), (400, 500), (600, 700)])
    inspection = await PDFInspectionService().inspect(content)

    assert inspection.page_count == 3
    assert [page.page_number for page in inspection.pages] == [1, 2, 3]
    assert [(page.width_points, page.height_points) for page in inspection.pages] == [
        (200, 300),
        (400, 500),
        (600, 700),
    ]


@pytest.mark.anyio
async def test_corrupted_pdf_is_rejected() -> None:
    with pytest.raises(CorruptedDocumentError):
        await PDFInspectionService().inspect(b"%PDF-1.7\nnot a valid pdf")


@pytest.mark.anyio
async def test_empty_pdf_is_rejected_during_upload_validation() -> None:
    with pytest.raises(EmptyDocumentError):
        await DocumentValidationService().validate("empty.pdf", b"")


@pytest.mark.anyio
async def test_encrypted_pdf_is_rejected() -> None:
    content = make_pdf(user_password="synthetic-password")
    with pytest.raises(EncryptedPDFError):
        await PDFInspectionService().inspect(content)


@pytest.mark.anyio
async def test_pdf_page_count_limit_is_enforced() -> None:
    content = make_pdf([(200, 300), (200, 300), (200, 300)])
    with pytest.raises(PDFPageLimitError):
        await PDFInspectionService(max_pages=2).inspect(content)


@pytest.mark.anyio
async def test_invalid_pdf_bytes_with_pdf_extension_are_rejected() -> None:
    validated = await DocumentValidationService().validate(
        "invalid.pdf", b"%PDF-1.4\nnot a pdf structure"
    )
    with pytest.raises(CorruptedDocumentError):
        await PDFInspectionService().inspect(validated.content)
