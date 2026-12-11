"""Validated request and response models for Ollama's generate API."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class OllamaGenerateRequest(BaseModel):
    """Payload accepted by ``POST /api/generate`` for non-streaming output."""

    model: str = Field(min_length=1)
    prompt: str
    stream: Literal[False] = False
    format: Literal["json"] | dict[str, Any] | None = None
    think: bool | None = None
    options: dict[str, Any] | None = None


class OllamaGenerateResponse(BaseModel):
    """Generate response fields returned by Ollama."""

    model_config = ConfigDict(extra="ignore")

    model: str
    response: str
    thinking: str | None = None
    done: bool
    done_reason: str | None = None
    total_duration: int | None = None
    load_duration: int | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None
    prompt_eval_duration: int | None = None
    eval_duration: int | None = None
