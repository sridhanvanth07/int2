"""Safe metadata schemas for ingested documents and rendered pages."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


DocumentType = Literal["image", "pdf"]
DocumentFormat = Literal["jpg", "jpeg", "png", "pdf"]
ProcessingStatus = Literal["processing", "ready"]


class DocumentPageMetadata(BaseModel):
    """Source dimensions and optional rendered raster dimensions for a page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    source_width: float = Field(gt=0)
    source_height: float = Field(gt=0)
    source_unit: Literal["points", "pixels"]
    rendered_width_pixels: int | None = Field(default=None, gt=0)
    rendered_height_pixels: int | None = Field(default=None, gt=0)
    rendered_format: Literal["png"] | None = None

    @model_validator(mode="after")
    def rendered_dimensions_are_complete(self) -> "DocumentPageMetadata":
        values = (
            self.rendered_width_pixels,
            self.rendered_height_pixels,
            self.rendered_format,
        )
        if any(value is not None for value in values) and any(
            value is None for value in values
        ):
            raise ValueError("rendered page dimensions and format must be set together")
        return self


class DocumentMetadata(BaseModel):
    """Metadata safe to return to the future API layer; contains no file content/path."""

    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    document_type: DocumentType
    file_format: DocumentFormat
    file_size_bytes: int = Field(gt=0)
    original_filename: str | None = None
    page_count: int = Field(ge=1)
    pdf_metadata_available: bool | None = None
    processing_status: ProcessingStatus
    pages: list[DocumentPageMetadata] = Field(default_factory=list)
    created_at: datetime
    expires_at: datetime

    @model_validator(mode="after")
    def page_metadata_matches_count(self) -> "DocumentMetadata":
        if self.pages and len(self.pages) != self.page_count:
            raise ValueError("page metadata count must match page_count")
        if self.processing_status == "ready" and len(self.pages) != self.page_count:
            raise ValueError("ready documents must include metadata for every page")
        if [page.page_number for page in self.pages] != list(
            range(1, len(self.pages) + 1)
        ):
            raise ValueError("page metadata must preserve one-based page order")
        return self
