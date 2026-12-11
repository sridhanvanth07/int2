"""Generic, document-agnostic information extraction result models."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


FieldStatus = Literal["extracted", "ambiguous", "uncertain"]
ExtractionStatus = Literal["complete", "partial", "no_information", "empty"]


class ExtractedField(BaseModel):
    """One meaningful value found in the supplied text."""

    model_config = ConfigDict(extra="forbid")

    semantic_key: str = Field(min_length=1, description="Dynamically inferred meaning")
    original_label: str | None = Field(
        description="Exact label from the source, or null when no label is present"
    )
    value: str | None = Field(
        description="Original value text, or null when interpretation is unresolved"
    )
    status: FieldStatus
    source_text: str = Field(
        min_length=1, description="Exact source span supporting this field"
    )
    source_region_ids: list[str] = Field(
        default_factory=list,
        description="OCR region IDs cited as evidence; empty for ordinary text extraction",
    )
    candidates: list[str] = Field(
        default_factory=list,
        description="Alternative interpretations, only when the value is ambiguous",
    )
    ambiguity: str | None = Field(
        default=None, description="Why the value is ambiguous or uncertain, when applicable"
    )


class ExtractionResult(BaseModel):
    """Structured extraction result with dynamically named fields."""

    model_config = ConfigDict(extra="forbid")

    fields: list[ExtractedField] = Field(default_factory=list)
    status: ExtractionStatus
    ambiguities: list[str] = Field(default_factory=list)
