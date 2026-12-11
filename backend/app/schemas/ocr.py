"""Validated, synthetic-friendly OCR document and region schemas."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BoundingBox(BaseModel):
    """Axis-aligned box in page pixel coordinates using left/top/right/bottom."""

    model_config = ConfigDict(extra="forbid")

    x_min: float = Field(ge=0)
    y_min: float = Field(ge=0)
    x_max: float = Field(gt=0)
    y_max: float = Field(gt=0)

    @model_validator(mode="after")
    def check_positive_area(self) -> "BoundingBox":
        if self.x_max <= self.x_min or self.y_max <= self.y_min:
            raise ValueError("bounding box must have positive width and height")
        return self


class OCRPageInfo(BaseModel):
    """Optional dimensions for one 1-indexed document page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class OCRRegion(BaseModel):
    """One recognized source region and its original OCR text."""

    model_config = ConfigDict(extra="forbid")

    region_id: str = Field(min_length=1)
    text: str
    bounding_box: BoundingBox
    confidence: float = Field(ge=0, le=1)
    page_number: int = Field(ge=1)


class OCRLine(BaseModel):
    """Visual line referencing unchanged OCR regions in reading order."""

    model_config = ConfigDict(extra="forbid")

    line_id: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    region_ids: list[str] = Field(min_length=1)
    bounding_box: BoundingBox
    reading_order: int = Field(ge=1)


class OCRBlock(BaseModel):
    """Spatially related lines in a page, ordered for deterministic reading."""

    model_config = ConfigDict(extra="forbid")

    block_id: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    line_ids: list[str] = Field(min_length=1)
    bounding_box: BoundingBox
    reading_order: int = Field(ge=1)


class OCRDocument(BaseModel):
    """OCR regions grouped under a document identifier."""

    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1)
    regions: list[OCRRegion] = Field(default_factory=list)
    pages: list[OCRPageInfo] = Field(default_factory=list)
    lines: list[OCRLine] = Field(default_factory=list)
    blocks: list[OCRBlock] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_region_and_page_references(self) -> "OCRDocument":
        region_ids = [region.region_id for region in self.regions]
        if len(region_ids) != len(set(region_ids)):
            raise ValueError("region_id values must be unique within an OCR document")

        page_numbers = [page.page_number for page in self.pages]
        if len(page_numbers) != len(set(page_numbers)):
            raise ValueError("page_number values must be unique within an OCR document")

        page_map = {page.page_number: page for page in self.pages}
        if page_map:
            for region in self.regions:
                page = page_map.get(region.page_number)
                if page is None:
                    raise ValueError(
                        f"region {region.region_id!r} refers to an undeclared page"
                    )
                box = region.bounding_box
                if box.x_max > page.width or box.y_max > page.height:
                    raise ValueError(
                        f"region {region.region_id!r} bounding box exceeds page dimensions"
                    )
        region_map = {region.region_id: region for region in self.regions}
        line_ids = [line.line_id for line in self.lines]
        if len(line_ids) != len(set(line_ids)):
            raise ValueError("line_id values must be unique within an OCR document")
        line_map = {line.line_id: line for line in self.lines}
        for line in self.lines:
            if any(region_id not in region_map for region_id in line.region_ids):
                raise ValueError(f"line {line.line_id!r} refers to an unknown region")
            if any(region_map[region_id].page_number != line.page_number for region_id in line.region_ids):
                raise ValueError(f"line {line.line_id!r} refers to a region on another page")
            if page_map and line.page_number not in page_map:
                raise ValueError(f"line {line.line_id!r} refers to an undeclared page")
            page = page_map.get(line.page_number)
            if page and (line.bounding_box.x_max > page.width or line.bounding_box.y_max > page.height):
                raise ValueError(f"line {line.line_id!r} bounding box exceeds page dimensions")
        block_ids = [block.block_id for block in self.blocks]
        if len(block_ids) != len(set(block_ids)):
            raise ValueError("block_id values must be unique within an OCR document")
        for block in self.blocks:
            if any(line_id not in line_map for line_id in block.line_ids):
                raise ValueError(f"block {block.block_id!r} refers to an unknown line")
            if any(line_map[line_id].page_number != block.page_number for line_id in block.line_ids):
                raise ValueError(f"block {block.block_id!r} refers to a line on another page")
            if page_map and block.page_number not in page_map:
                raise ValueError(f"block {block.block_id!r} refers to an undeclared page")
            page = page_map.get(block.page_number)
            if page and (block.bounding_box.x_max > page.width or block.bounding_box.y_max > page.height):
                raise ValueError(f"block {block.block_id!r} bounding box exceeds page dimensions")
        return self
