import pytest
from pydantic import ValidationError

from app.schemas.ocr import BoundingBox, OCRBlock, OCRDocument, OCRLine, OCRPageInfo, OCRRegion
from app.services.text_organization.organizer import TextOrganizer


def _region(region_id: str, text: str, box: tuple[float, float, float, float]) -> OCRRegion:
    return OCRRegion(
        region_id=region_id,
        text=text,
        bounding_box=BoundingBox(x_min=box[0], y_min=box[1], x_max=box[2], y_max=box[3]),
        confidence=0.9,
        page_number=1,
    )


def test_regions_on_same_visual_row_form_one_line_and_text_is_unchanged() -> None:
    regions = [
        _region("r2", "Value ", (75, 20, 130, 40)),
        _region("r1", "Label:", (10, 18, 65, 38)),
    ]
    organized = TextOrganizer().organize(regions, page_number=1, width=400, height=300)
    assert len(organized.lines) == 1
    assert organized.lines[0].region_ids == ["r1", "r2"]
    assert [region.text for region in organized.regions_in_reading_order] == ["Label:", "Value "]
    assert organized.lines[0].bounding_box.x_min == 10
    assert organized.lines[0].bounding_box.x_max == 130


def test_distant_columns_are_split_and_read_top_to_bottom_by_column() -> None:
    regions = [
        _region("right-bottom", "RB", (240, 70, 300, 90)),
        _region("left-bottom", "LB", (10, 70, 70, 90)),
        _region("right-top", "RT", (240, 20, 300, 40)),
        _region("left-top", "LT", (10, 20, 70, 40)),
    ]
    organized = TextOrganizer().organize(regions, page_number=1, width=400, height=300)
    assert [line.region_ids for line in organized.lines] == [
        ["left-top"],
        ["left-bottom"],
        ["right-top"],
        ["right-bottom"],
    ]
    assert [region.region_id for region in organized.regions_in_reading_order] == [
        "left-top",
        "left-bottom",
        "right-top",
        "right-bottom",
    ]
    assert [block.line_ids for block in organized.blocks] == [
        ["page-0001-line-000001", "page-0001-line-000002"],
        ["page-0001-line-000003", "page-0001-line-000004"],
    ]


def test_empty_page_is_valid_and_returns_no_lines_or_blocks() -> None:
    organized = TextOrganizer().organize([], page_number=3, width=100, height=100)
    assert organized.regions_in_reading_order == []
    assert organized.lines == []
    assert organized.blocks == []


def test_ocr_document_schema_additions_are_backward_compatible() -> None:
    document = OCRDocument(document_id="legacy", regions=[], pages=[])
    assert document.lines == []
    assert document.blocks == []


def test_ocr_document_validates_line_block_references_and_geometry() -> None:
    region = _region("r1", "text", (1, 2, 20, 12))
    line = OCRLine(
        line_id="l1",
        page_number=1,
        region_ids=["r1"],
        bounding_box=region.bounding_box,
        reading_order=1,
    )
    block = OCRBlock(
        block_id="b1",
        page_number=1,
        line_ids=["l1"],
        bounding_box=region.bounding_box,
        reading_order=1,
    )
    document = OCRDocument(
        document_id="doc",
        pages=[OCRPageInfo(page_number=1, width=100, height=100)],
        regions=[region],
        lines=[line],
        blocks=[block],
    )
    assert document.blocks[0].line_ids == ["l1"]
    with pytest.raises(ValidationError, match="unknown region"):
        OCRDocument(
            document_id="bad",
            pages=[OCRPageInfo(page_number=1, width=100, height=100)],
            lines=[line.model_copy(update={"region_ids": ["missing"]})],
        )
