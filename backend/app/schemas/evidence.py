"""Structured results from deterministic OCR evidence verification."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


EvidenceStatus = Literal["supported", "insufficient", "ambiguous"]


class EvidenceReference(BaseModel):
    """A reference to an original OCR region, never model-authored source text."""

    model_config = ConfigDict(extra="forbid")

    region_id: str = Field(min_length=1)
    source_text: str
    page_number: int = Field(ge=1)


class EvidenceResult(BaseModel):
    """Verification outcome for one extracted field."""

    model_config = ConfigDict(extra="forbid")

    status: EvidenceStatus
    referenced_regions: list[EvidenceReference] = Field(default_factory=list)
    supporting_text: str = ""
    issues: list[str] = Field(default_factory=list)


class FieldEvidence(BaseModel):
    """Evidence outcome correlated with a field's stable position in a result."""

    model_config = ConfigDict(extra="forbid")

    field_index: int = Field(ge=0)
    semantic_key: str
    result: EvidenceResult


class EvidenceReport(BaseModel):
    """Per-field evidence results for one OCR document and extraction result."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    fields: list[FieldEvidence] = Field(default_factory=list)
