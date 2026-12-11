import json

import httpx
import pytest

from app.services.ollama import (
    OllamaAPIError,
    OllamaClient,
    OllamaConnectionError,
    OllamaInvalidJSONError,
    OllamaInvalidResponseError,
    OllamaTimeoutError,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_successful_generation_sends_non_streaming_payload_and_parses_metadata() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["payload"] = json.loads(request.content)
        captured["timeout"] = request.extensions["timeout"]
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "response": "Hello from a mock.",
                "thinking": "brief reasoning",
                "done": True,
                "done_reason": "stop",
                "total_duration": 12,
                "load_duration": 3,
                "prompt_eval_count": 4,
                "eval_count": 5,
                "prompt_eval_duration": 2,
                "eval_duration": 7,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        async with OllamaClient(
            base_url="http://ollama.test/",
            model="qwen3:4b",
            timeout_seconds=19,
            http_client=http_client,
        ) as client:
            result = await client.generate("Say hello")

    assert captured["url"] == "http://ollama.test/api/generate"
    assert captured["payload"] == {
        "model": "qwen3:4b",
        "prompt": "Say hello",
        "stream": False,
    }
    assert captured["timeout"]["read"] == 19
    assert result.model == "qwen3:4b"
    assert result.response == "Hello from a mock."
    assert result.thinking == "brief reasoning"
    assert result.done is True
    assert result.done_reason == "stop"
    assert result.total_duration == 12
    assert result.load_duration == 3
    assert result.prompt_eval_count == 4
    assert result.eval_count == 5
    assert result.prompt_eval_duration == 2
    assert result.eval_duration == 7


@pytest.mark.anyio
async def test_thinking_and_metadata_are_optional() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"model": "qwen3:4b", "response": "Answer", "done": True}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaClient(http_client=http_client)
        result = await client.generate("Question")

    assert result.response == "Answer"
    assert result.thinking is None
    assert result.total_duration is None


@pytest.mark.anyio
async def test_model_override_is_sent() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return httpx.Response(200, json={"model": "other-model", "response": "ok", "done": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaClient(model="default", http_client=http_client)
        await client.generate("Prompt", model="other-model")

    assert captured["payload"] == {
        "model": "other-model",
        "prompt": "Prompt",
        "stream": False,
    }


@pytest.mark.anyio
async def test_connection_failure_is_translated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaClient(http_client=http_client)
        with pytest.raises(OllamaConnectionError):
            await client.generate("Prompt")


@pytest.mark.anyio
async def test_timeout_is_translated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaClient(http_client=http_client, timeout_seconds=1)
        with pytest.raises(OllamaTimeoutError):
            await client.generate("Prompt")


@pytest.mark.anyio
async def test_http_error_is_translated_without_echoing_response_body() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="service unavailable")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaClient(http_client=http_client)
        with pytest.raises(OllamaAPIError) as exc_info:
            await client.generate("Prompt")

    assert exc_info.value.status_code == 503


@pytest.mark.anyio
async def test_invalid_json_is_translated() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaClient(http_client=http_client)
        with pytest.raises(OllamaInvalidJSONError):
            await client.generate("Prompt")


@pytest.mark.anyio
async def test_missing_response_field_is_translated() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"model": "qwen3:4b", "done": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OllamaClient(http_client=http_client)
        with pytest.raises(OllamaInvalidResponseError):
            await client.generate("Prompt")
