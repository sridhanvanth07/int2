"""Opt-in real inference check against the local Ollama service."""

import asyncio
import sys
from time import perf_counter

from app.services.ollama import OllamaClient, OllamaError


async def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print("REAL INFERENCE - local Ollama; this is not a mocked test.", flush=True)
    async with OllamaClient(model="qwen3:4b") as client:
        started = perf_counter()
        result = await client.generate("Reply with a short greeting.")
        elapsed = perf_counter() - started

    print(f"Model: {result.model}")
    print(f"Response: {result.response}")
    print(f"Inference duration: {elapsed:.2f} seconds")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except OllamaError as exc:
        raise SystemExit(f"REAL INFERENCE FAILED: {exc}") from exc
