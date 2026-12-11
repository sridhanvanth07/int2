"""Opt-in local PaddleOCR inference check; never run by the unit test suite."""

import argparse
import asyncio
from pathlib import Path
import sys
import time

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ocr.service import PaddleOCRService
from app.services.ocr.engine import LANGUAGE_PROFILES
from app.schemas.ocr import OCRDocument
from app.services.preprocessing.pipeline import ImagePreprocessingPipeline


async def _run(image_path: Path, language: str) -> None:
    source = image_path.read_bytes()
    preprocessed = ImagePreprocessingPipeline().preprocess(source)
    started = time.perf_counter()
    document = await PaddleOCRService().recognize_preprocessed_image(
        preprocessed.image_bytes,
        language=language,  # type: ignore[arg-type]
    )
    elapsed = time.perf_counter() - started
    validated = OCRDocument.model_validate(document.model_dump())
    if not validated.regions:
        raise RuntimeError("Real PaddleOCR inference returned no recognized text regions")
    region_ids = [region.region_id for region in validated.regions]
    if len(region_ids) != len(set(region_ids)):
        raise RuntimeError("OCR result contains duplicate region IDs")
    if len(validated.lines) == 0 or len(validated.blocks) == 0:
        raise RuntimeError("Text organization returned no lines or blocks")

    profile = LANGUAGE_PROFILES[language]
    print("REAL INFERENCE (local PaddleOCR; not mocked)")
    print(f"Language: {language}")
    print(f"Detector model: {profile.detector_model}")
    print(f"Recognition model: {profile.recognizer_model}")
    print("Input image: accepted")
    print("PaddleOCR initialization and inference: passed")
    print(f"Recognized regions: {len(validated.regions)}")
    print(f"Bounding boxes schema-validated: {len(validated.regions)}")
    print(f"Confidence scores preserved: {len(validated.regions)}")
    print(f"Unique region IDs: {len(region_ids)}")
    print(f"Organized lines: {len(validated.lines)}")
    print(f"Organized blocks: {len(validated.blocks)}")
    print("OCRDocument round-trip validation: passed")
    print(f"Inference duration: {elapsed:.3f} seconds")
    print("Recognized text is omitted to avoid writing document contents to terminal logs.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Local JPG, JPEG, or PNG image")
    parser.add_argument("--language", choices=("en", "ta", "hi"), default="en")
    args = parser.parse_args()
    if not args.image.is_file():
        parser.error("image path must refer to an existing file")
    asyncio.run(_run(args.image, args.language))


if __name__ == "__main__":
    main()
