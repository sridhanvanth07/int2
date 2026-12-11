"""Local PaddleOCR recognition service, independent of downstream extraction."""

import asyncio
from collections.abc import Mapping, Sequence
import math
from typing import Any
import uuid

import numpy as np

from app.schemas.ocr import (
    BoundingBox,
    OCRDocument,
    OCRPageInfo,
    OCRRegion,
)
from app.services.ingestion.sessions import TemporaryDocumentSessionStore
from app.services.ocr.engine import OCRLanguage, PaddleOCREngineRegistry, default_engine_registry
from app.services.ocr.exceptions import (
    OCRInferenceError,
    OCRInvalidInputError,
    OCRInvalidOutputError,
)
from app.services.preprocessing.decoder import ImageDecoder
from app.services.preprocessing.exceptions import ImageDecodeError
from app.services.preprocessing.pipeline import ImagePreprocessingPipeline
from app.services.text_organization.organizer import TextOrganizer


class PaddleOCRService:
    """Recognize preprocessed images and return geometry-preserving OCR documents."""

    def __init__(
        self,
        *,
        engine_registry: PaddleOCREngineRegistry | None = None,
        decoder: ImageDecoder | None = None,
        organizer: TextOrganizer | None = None,
        session_store: TemporaryDocumentSessionStore | None = None,
        preprocessing_pipeline: ImagePreprocessingPipeline | None = None,
    ) -> None:
        self.engine_registry = engine_registry or default_engine_registry
        self.decoder = decoder or ImageDecoder()
        self.organizer = organizer or TextOrganizer()
        self.session_store = session_store
        self.preprocessing_pipeline = preprocessing_pipeline

    async def recognize_preprocessed_pages(
        self,
        document_id: str,
        pages: Sequence[tuple[int, bytes]],
        *,
        language: OCRLanguage = "en",
    ) -> OCRDocument:
        """Recognize supplied preprocessed raster pages, retaining their page numbers."""
        if not document_id:
            raise ValueError("document_id must not be empty")
        numbers = [number for number, _ in pages]
        if any(number < 1 for number in numbers) or len(numbers) != len(set(numbers)):
            raise ValueError("pages must have unique, one-based page numbers")

        page_infos: list[OCRPageInfo] = []
        regions: list[OCRRegion] = []
        lines = []
        blocks = []
        for page_number, image_bytes in sorted(pages, key=lambda page: page[0]):
            page_info, page_regions = await asyncio.to_thread(
                self._recognize_page_sync, image_bytes, page_number, language
            )
            organization = self.organizer.organize(
                page_regions,
                page_number=page_number,
                width=page_info.width,
                height=page_info.height,
            )
            page_infos.append(page_info)
            regions.extend(organization.regions_in_reading_order)
            lines.extend(organization.lines)
            blocks.extend(organization.blocks)

        try:
            return OCRDocument(
                document_id=document_id,
                pages=page_infos,
                regions=regions,
                lines=lines,
                blocks=blocks,
            )
        except Exception:
            raise OCRInvalidOutputError("OCR results failed document schema validation") from None

    async def recognize_preprocessed_image(
        self,
        image_bytes: bytes,
        *,
        page_number: int = 1,
        document_id: str | None = None,
        language: OCRLanguage = "en",
    ) -> OCRDocument:
        """Convenience method for one preprocessed image."""
        return await self.recognize_preprocessed_pages(
            document_id or str(uuid.uuid4()),
            [(page_number, image_bytes)],
            language=language,
        )

    async def recognize_session(
        self,
        session_id: str,
        *,
        language: OCRLanguage = "en",
    ) -> OCRDocument:
        """Preprocess and OCR each page in an existing Phase 4 temporary session."""
        store = self.session_store or TemporaryDocumentSessionStore()
        metadata = await store.get_session(session_id)
        pipeline = self.preprocessing_pipeline or ImagePreprocessingPipeline(
            session_store=store
        )
        page_inputs: list[tuple[int, bytes]] = []
        for page in metadata.pages:
            if metadata.document_type == "pdf":
                processed = await pipeline.preprocess_session_page(
                    session_id, page.page_number
                )
            else:
                original = await store.read_original(session_id)
                processed = pipeline.preprocess(
                    original,
                    session_id=session_id,
                    page_number=page.page_number,
                )
            page_inputs.append((page.page_number, processed.image_bytes))
        return await self.recognize_preprocessed_pages(
            metadata.document_id,
            page_inputs,
            language=language,
        )

    def _recognize_page_sync(
        self, image_bytes: bytes, page_number: int, language: OCRLanguage
    ) -> tuple[OCRPageInfo, list[OCRRegion]]:
        try:
            decoded = self.decoder.decode(image_bytes)
        except ImageDecodeError:
            raise OCRInvalidInputError("OCR input must be a valid JPG, JPEG, or PNG image") from None
        height, width = decoded.pixels.shape[:2]
        handle = self.engine_registry.get(language)
        try:
            with handle.inference_lock:
                raw_results = handle.engine.predict(decoded.pixels)
        except Exception:
            raise OCRInferenceError("PaddleOCR inference failed") from None

        try:
            regions = self._regions_from_result(raw_results, page_number, width, height)
        except OCRInvalidOutputError:
            raise
        except Exception:
            raise OCRInvalidOutputError("PaddleOCR returned an invalid result structure") from None
        return OCRPageInfo(page_number=page_number, width=width, height=height), regions

    @staticmethod
    def _regions_from_result(
        raw_results: Any, page_number: int, width: int, height: int
    ) -> list[OCRRegion]:
        if raw_results is None:
            raise OCRInvalidOutputError("PaddleOCR returned no result object")
        if isinstance(raw_results, Mapping):
            results = [raw_results]
        else:
            try:
                results = list(raw_results)
            except Exception:
                raise OCRInvalidOutputError("PaddleOCR returned an invalid result collection") from None
        if not results:
            return []
        if len(results) != 1 or not isinstance(results[0], Mapping):
            raise OCRInvalidOutputError("PaddleOCR returned an unexpected number of image results")
        result = results[0]
        if "error" in result:
            raise OCRInvalidOutputError("PaddleOCR reported a malformed image result")
        texts = PaddleOCRService._to_sequence(result.get("rec_texts"), "rec_texts")
        scores = PaddleOCRService._to_sequence(result.get("rec_scores"), "rec_scores")
        use_polygons = "rec_boxes" not in result
        boxes_value = result.get("rec_boxes", result.get("rec_polys"))
        boxes = PaddleOCRService._box_sequence(boxes_value, flatten_polygons=use_polygons)
        if not (len(texts) == len(scores) == len(boxes)):
            raise OCRInvalidOutputError("PaddleOCR text, confidence, and box counts do not match")

        regions: list[OCRRegion] = []
        for index, (text, score, box) in enumerate(zip(texts, scores, boxes), start=1):
            if not isinstance(text, str):
                raise OCRInvalidOutputError("PaddleOCR returned non-text region content")
            try:
                confidence = float(score)
                coordinates = [float(value) for value in box]
                if not math.isfinite(confidence) or not all(math.isfinite(value) for value in coordinates):
                    raise ValueError
                if len(coordinates) == 8:
                    xs, ys = coordinates[0::2], coordinates[1::2]
                    x_min, y_min, x_max, y_max = min(xs), min(ys), max(xs), max(ys)
                elif len(coordinates) == 4:
                    x_min, y_min, x_max, y_max = coordinates
                else:
                    raise ValueError
                region = OCRRegion(
                    region_id=f"page-{page_number:04d}-region-{index:06d}",
                    text=text,
                    bounding_box=BoundingBox(
                        x_min=x_min,
                        y_min=y_min,
                        x_max=x_max,
                        y_max=y_max,
                    ),
                    confidence=confidence,
                    page_number=page_number,
                )
                if x_max > width or y_max > height:
                    raise ValueError
            except Exception:
                raise OCRInvalidOutputError(
                    "PaddleOCR returned invalid confidence or bounding-box values"
                ) from None
            regions.append(region)
        return regions

    @staticmethod
    def _to_sequence(value: Any, field: str) -> list[Any]:
        if value is None:
            raise OCRInvalidOutputError(f"PaddleOCR result is missing {field}")
        if isinstance(value, np.ndarray):
            return value.tolist()
        if isinstance(value, (str, bytes)):
            raise OCRInvalidOutputError(f"PaddleOCR field {field} is not a sequence")
        try:
            return list(value)
        except Exception:
            raise OCRInvalidOutputError(f"PaddleOCR field {field} is not a sequence") from None

    @staticmethod
    def _box_sequence(value: Any, *, flatten_polygons: bool = False) -> list[list[Any]]:
        if value is None:
            raise OCRInvalidOutputError("PaddleOCR result is missing recognized boxes")
        if isinstance(value, np.ndarray):
            boxes = value.tolist()
        else:
            try:
                boxes = list(value)
            except Exception:
                raise OCRInvalidOutputError("PaddleOCR boxes are not a sequence") from None
        converted: list[list[Any]] = []
        for box in boxes:
            if isinstance(box, (str, bytes)):
                converted.append([])
                continue
            values = list(box)
            if flatten_polygons and values and isinstance(values[0], (list, tuple)):
                values = [coordinate for point in values for coordinate in point]
            converted.append(values)
        return converted
