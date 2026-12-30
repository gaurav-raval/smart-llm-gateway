"""Unit tests for LLMService retry eligibility, bounded retries, and fallback."""

from __future__ import annotations

import asyncio
from typing import Any, List

import pytest

from app.core.config import Settings
from app.schemas.chat import ChatMessage
from app.services.llm_service import GatewayLLMError, LLMService, is_retryable_error


class _TransientError(Exception):
    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.status_code = status_code


class _AuthError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.status_code = 401


def _fake_response(text: str, prompt_tokens: int = 10, completion_tokens: int = 5) -> dict[str, Any]:
    return {
        "choices": [{"message": {"content": text}}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def test_is_retryable_error_classification() -> None:
    assert is_retryable_error(_TransientError("unavailable", status_code=503)) is True
    assert is_retryable_error(_TransientError("rate limit", status_code=429)) is True
    assert is_retryable_error(TimeoutError("timed out")) is True
    assert is_retryable_error(_AuthError("bad key")) is False
    assert is_retryable_error(_TransientError("bad request", status_code=400)) is False


def test_retries_transient_error_and_succeeds(test_settings: Settings) -> None:
    attempts: List[str] = []

    async def fake_caller(**kwargs: Any) -> dict[str, Any]:
        attempts.append(kwargs["model"])
        if len(attempts) == 1:
            raise _TransientError("temporary 503", status_code=503)
        return _fake_response("Recovered on retry.")

    service = LLMService(settings=test_settings, caller=fake_caller)
    result = asyncio.run(
        service.complete(
            primary_model="gpt-4o-mini",
            fallback_model="gemini/gemini-2.0-flash",
            messages=[ChatMessage(role="user", content="Hi")],
        )
    )

    assert result.content == "Recovered on retry."
    assert result.fallback_used is False
    assert result.retry_count == 1
    assert attempts == ["gpt-4o-mini", "gpt-4o-mini"]


def test_falls_back_after_primary_exhausts_retries(test_settings: Settings) -> None:
    attempts: List[str] = []

    async def fake_caller(**kwargs: Any) -> dict[str, Any]:
        model = kwargs["model"]
        attempts.append(model)
        if model == "gpt-4o-mini":
            raise _TransientError("primary down", status_code=503)
        return _fake_response("Served by Gemini fallback.")

    service = LLMService(settings=test_settings, caller=fake_caller)
    result = asyncio.run(
        service.complete(
            primary_model="gpt-4o-mini",
            fallback_model="gemini/gemini-2.0-flash",
            messages=[ChatMessage(role="user", content="Hi")],
        )
    )

    assert result.content == "Served by Gemini fallback."
    assert result.model == "gemini/gemini-2.0-flash"
    assert result.provider == "gemini"
    assert result.fallback_used is True
    assert result.primary_model_failed == "gpt-4o-mini"
    # 1 initial attempt + 2 retries on primary, then 1 fallback attempt.
    assert attempts == ["gpt-4o-mini", "gpt-4o-mini", "gpt-4o-mini", "gemini/gemini-2.0-flash"]


def test_auth_error_is_not_retried_and_raises_sanitized_when_no_fallback(test_settings: Settings) -> None:
    attempts: List[str] = []

    async def fake_caller(**kwargs: Any) -> dict[str, Any]:
        attempts.append(kwargs["model"])
        raise _AuthError("secret-token-must-not-leak")

    service = LLMService(settings=test_settings, caller=fake_caller)
    with pytest.raises(GatewayLLMError) as exc_info:
        asyncio.run(
            service.complete(
                primary_model="gpt-4o-mini",
                fallback_model=None,
                messages=[ChatMessage(role="user", content="Hi")],
            )
        )

    assert attempts == ["gpt-4o-mini"]
    assert "secret-token-must-not-leak" not in exc_info.value.message
    assert "401" in exc_info.value.message
