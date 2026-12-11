"""Reusable HTTP client for the local Ollama service."""

from app.services.ollama.client import OllamaClient
from app.services.ollama.exceptions import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaError,
    OllamaInvalidJSONError,
    OllamaInvalidResponseError,
    OllamaTimeoutError,
)
from app.services.ollama.schemas import OllamaGenerateRequest, OllamaGenerateResponse

__all__ = [
    "OllamaAPIError",
    "OllamaClient",
    "OllamaConnectionError",
    "OllamaError",
    "OllamaGenerateRequest",
    "OllamaGenerateResponse",
    "OllamaInvalidJSONError",
    "OllamaInvalidResponseError",
    "OllamaTimeoutError",
]
