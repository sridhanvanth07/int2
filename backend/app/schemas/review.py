"""Generic customer review schemas independent of document and PDF layout."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

OCRLanguage = Literal["en", "ta", "hi"]


class ReviewEvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str = Field(min_length=1)
    page_number: int = Field(ge=1)


class ReviewField(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_id: str = Field(min_length=1)
    semantic_key: str = Field(min_length=1)
    original_label: str | None = None
    original_value: str | None = None
    current_value: str | None = None
    value_origin: Literal["extraction", "customer_correction"] = "extraction"
    corrected: bool = False
    missing_value: bool = False
    reviewed: bool = False
    extraction_status: Literal["extracted", "ambiguous", "uncertain"]
    evidence_status: Literal["supported", "insufficient", "ambiguous"]
    source_region_ids: list[str] = Field(default_factory=list)
    evidence_references: list["ReviewEvidenceReference"] = Field(default_factory=list)
    candidates: list[str] = Field(default_factory=list)
    ambiguity: str | None = None
    evidence_issues: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def review_flags_match_current_value(self) -> "ReviewField":
        is_missing = self.current_value is None or not self.current_value.strip()
        if self.missing_value != is_missing:
            raise ValueError("missing_value must match the current reviewed value")
        if self.corrected != (self.value_origin == "customer_correction"):
            raise ValueError("corrected and value_origin must be consistent")
        if self.corrected and self.current_value == self.original_value:
            raise ValueError("a customer correction must differ from the original value")
        return self


class ReviewState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    extraction_status: Literal["complete", "partial", "no_information", "empty"]
    fields: list[ReviewField] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    confirmed: bool = False
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None = None

    @model_validator(mode="after")
    def confirmation_requires_reviewed_fields(self) -> "ReviewState":
        if self.confirmed != (self.confirmed_at is not None):
            raise ValueError("confirmed state and confirmation timestamp must match")
        if self.confirmed and any(not field.reviewed for field in self.fields):
            raise ValueError("all fields must be reviewed before confirmation")
        return self


class ReviewFieldUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_id: str = Field(min_length=1)
    value: str | None = Field(default=None, max_length=10_000)
    reviewed: bool | None = None

    @model_validator(mode="after")
    def must_update_value_or_reviewed_flag(self) -> "ReviewFieldUpdate":
        if (
            "value" not in self.model_fields_set
            and ("reviewed" not in self.model_fields_set or self.reviewed is None)
        ):
            raise ValueError("each update must change a value or review status")
        return self


class ReviewUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    updates: list[ReviewFieldUpdate] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def field_ids_must_be_unique(self) -> "ReviewUpdateRequest":
        identifiers = [update.field_id for update in self.updates]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("a field may only be updated once per request")
        return self


class ReviewConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmed: Literal[True]


class ReviewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: OCRLanguage = "en"
