"""Run opt-in, real Qwen3:4B extraction on synthetic example texts."""

import asyncio
import sys
from time import perf_counter

from app.services.extraction import InformationExtractionService
from app.services.extraction.exceptions import ExtractionError
from app.services.ollama import OllamaClient, OllamaError

SAMPLES = [
    (
        "Labeled and ambiguous values",
        "Order reference: RP-7319\nDispatch window: 09:00 or 14:00",
    ),
    (
        "Unlabeled personal-like sample",
        "Leila Noor\nleila.noor@example.test\n+1 555 0108",
    ),
    (
        "Unfamiliar measurement fields",
        "Signal offset: 0.82 Hz\nCalibration curve: type C",
    ),
    (
        "Text with OCR-like mistakes",
        "Invo1ce totaI: $1O8.5O\nRef: ABCl23",
    ),
]


async def main() -> bool:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print("REAL INFERENCE - local Ollama/Qwen3:4B; these are not mocked tests.", flush=True)
    failures = 0

    async with OllamaClient(model="qwen3:4b") as client:
        service = InformationExtractionService(client)
        for label, text in SAMPLES:
            started = perf_counter()

            try:
                result = await service.extract(text)
            except (ExtractionError, OllamaError) as exc:
                failures += 1
                print(f"\nSample: {label}")
                print(f"Extraction failed safely: {exc}")
                print(f"Inference duration: {perf_counter() - started:.2f} seconds")
                continue

            elapsed = perf_counter() - started

            print(f"\nSample: {label}")
            print(f"Status: {result.status}")
            print(f"Inference duration: {elapsed:.2f} seconds")
            for field in result.fields:
                print(
                    f"- {field.semantic_key}: {field.value!r} "
                    f"(status={field.status}, candidates={field.candidates!r})"
                )
            if result.ambiguities:
                print(f"Ambiguities: {result.ambiguities!r}")
    return failures == 0


if __name__ == "__main__":
    try:
        if not asyncio.run(main()):
            raise SystemExit("One or more real inference samples failed validation.")
    except (ExtractionError, OllamaError) as exc:
        raise SystemExit(f"REAL INFERENCE FAILED: {exc}") from exc
