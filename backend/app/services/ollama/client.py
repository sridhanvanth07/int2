"""Reusable asynchronous HTTPX client for Ollama's generate endpoint."""

from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import settings
from app.services.ollama.exceptions import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaInvalidJSONError,
    OllamaInvalidResponseError,
    OllamaTimeoutError,
)
from app.services.ollama.schemas import OllamaGenerateRequest, OllamaGenerateResponse


class OllamaClient:
    """A reusable client; one instance reuses its HTTP connection pool."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        http_client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout_seconds = (
            settings.ollama_timeout_seconds if timeout_seconds is None else timeout_seconds
        )
        self._owns_http_client = http_client is None
        self._http_client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds), transport=transport
        )

    async def generate(
        self,
        prompt: str,
        *,
        model: str | None = None,
        format: str | dict[str, Any] | None = None,
        think: bool | None = None,
        options: dict[str, Any] | None = None,
    ) -> OllamaGenerateResponse:
        """Generate a non-streaming response and validate the returned fields."""
        payload = OllamaGenerateRequest(
            model=self.model if model is None else model,
            prompt=prompt,
            format=format,
            think=think,
            options=options,
        )

        try:
            response = await self._http_client.post(
                f"{self.base_url}/api/generate",
                json=payload.model_dump(exclude_none=True),
                timeout=self.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError(
                f"Ollama request exceeded {self.timeout_seconds:g} seconds"
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaConnectionError("Could not connect to the Ollama endpoint") from exc

        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise OllamaAPIError(exc.response.status_code) from exc

        try:
            data: Any = response.json()
        except (ValueError, UnicodeDecodeError) as exc:
            raise OllamaInvalidJSONError("Ollama returned invalid JSON") from exc

        try:
            return OllamaGenerateResponse.model_validate(data)
        except ValidationError as exc:
            raise OllamaInvalidResponseError(
                "Ollama response is missing required fields or has invalid field types"
            ) from exc

    async def aclose(self) -> None:
        """Close the owned connection pool; injected clients remain caller-owned."""
        if self._owns_http_client:
            await self._http_client.aclose()

    async def __aenter__(self) -> "OllamaClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()
