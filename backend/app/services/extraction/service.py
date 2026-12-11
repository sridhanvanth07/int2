"""Orchestrates generic text extraction without coupling prompts to HTTPX."""

import json
from typing import Any

from pydantic import ValidationError

from app.schemas.extraction import ExtractionResult
from app.schemas.ocr import OCRDocument
from app.services.extraction.exceptions import (
    ExtractionInvalidJSONError,
    ExtractionValidationError,
)
from app.services.extraction.prompts import (
    build_extraction_prompt,
    build_ocr_extraction_prompt,
)
from app.services.ollama.client import OllamaClient


class InformationExtractionService:
    """Extract dynamic semantic fields from text using an existing Ollama client."""

    def __init__(self, ollama_client: OllamaClient) -> None:
        self._ollama_client = ollama_client

    async def extract(self, text: str) -> ExtractionResult:
        """Return validated fields; empty input is handled without model inference."""
        if not text.strip():
            return ExtractionResult(fields=[], status="empty", ambiguities=[])

        result = await self._generate_result(build_extraction_prompt(text))
        result = self._preserve_verbatim_text(text, result)
        return self._finalize_status(result)

    async def extract_ocr_document(self, document: OCRDocument) -> ExtractionResult:
        """Extract from OCR regions, requiring explicit region citations per field."""
        if not document.regions or not any(region.text.strip() for region in document.regions):
            return ExtractionResult(fields=[], status="empty", ambiguities=[])

        result = await self._generate_result(build_ocr_extraction_prompt(document))
        if any(not field.source_region_ids for field in result.fields):
            raise ExtractionValidationError(
                "Every OCR-extracted field must cite at least one source region ID"
            )
        return self._finalize_status(result)

    async def _generate_result(self, prompt: str) -> ExtractionResult:
        model_result = await self._ollama_client.generate(
            prompt,
            format=ExtractionResult.model_json_schema(),
            think=False,
            options={"temperature": 0},
        )

        try:
            generated_json: Any = json.loads(model_result.response)
        except json.JSONDecodeError:
            raise ExtractionInvalidJSONError(
                "The model response was not valid JSON"
            ) from None

        try:
            result = ExtractionResult.model_validate(generated_json)
        except ValidationError:
            raise ExtractionValidationError(
                "The model JSON did not match the extraction result schema"
            ) from None
        return result

    @staticmethod
    def _preserve_verbatim_text(text: str, result: ExtractionResult) -> ExtractionResult:
        fields = []
        ambiguities = list(result.ambiguities)
        downgraded_value = False
        for field in result.fields:
            if field.source_text not in text:
                raise ExtractionValidationError(
                    "An extracted source_text span was not found verbatim in the input"
                )
            updates: dict[str, Any] = {}
            comparable_names = {
                field.semantic_key.casefold().replace("_", " ").replace("-", " ").strip(),
            }
            if field.original_label is not None:
                comparable_names.add(field.original_label.casefold().strip())
            valid_candidates = [
                candidate
                for candidate in field.candidates
                if candidate != field.value
                and candidate.casefold().replace("_", " ").replace("-", " ").strip()
                not in comparable_names
            ]
            if valid_candidates != field.candidates:
                updates["candidates"] = valid_candidates
            if field.original_label is not None and field.original_label not in field.source_text:
                updates["original_label"] = None
                updates["status"] = "uncertain"
                updates["ambiguity"] = "The model label was not quoted verbatim; the label was withheld."
            if field.value is not None and field.value not in field.source_text:
                updates.update(
                    value=None,
                    status="uncertain",
                    candidates=[],
                    ambiguity="The model value was not quoted verbatim; the value was withheld.",
                )
                ambiguities.append(
                    f"A non-verbatim value for {field.semantic_key} was withheld."
                )
                downgraded_value = True
            fields.append(field.model_copy(update=updates) if updates else field)

        if fields != result.fields or ambiguities != result.ambiguities:
            result = result.model_copy(update={"fields": fields, "ambiguities": ambiguities})
        if downgraded_value:
            return result.model_copy(update={"status": "partial"})
        return result

    @staticmethod
    def _finalize_status(result: ExtractionResult) -> ExtractionResult:
        if not result.fields:
            return result.model_copy(update={"status": "no_information"})
        if result.ambiguities or any(
            field.status in {"ambiguous", "uncertain"} for field in result.fields
        ):
            return result.model_copy(update={"status": "partial"})
        return result.model_copy(update={"status": "complete"})
