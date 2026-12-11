"""Typed errors raised while communicating with Ollama."""


class OllamaError(Exception):
    """Base class for Ollama client failures."""


class OllamaConnectionError(OllamaError):
    """The Ollama endpoint could not be reached."""


class OllamaTimeoutError(OllamaError):
    """Ollama did not respond within the configured timeout."""


class OllamaAPIError(OllamaError):
    """Ollama returned a non-success HTTP status."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"Ollama returned HTTP {status_code}")


class OllamaInvalidJSONError(OllamaError):
    """Ollama returned a body that is not valid JSON."""


class OllamaInvalidResponseError(OllamaError):
    """Ollama returned JSON that does not match the expected response shape."""
