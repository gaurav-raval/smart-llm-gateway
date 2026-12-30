"""LiteLLM provider abstraction with timeout, bounded retry, and fallback.

Key reliability behaviors:
- Calls providers via `litellm.acompletion(...)` so OpenAI, Gemini, and other
  providers share one request/response interface.
- Applies a configurable per-attempt request timeout.
- Retries **only transient failures** (timeouts, HTTP 429 rate limits, 5xx
  errors, temporary connection errors) with bounded exponential backoff.
- Does **not** retry authentication errors, bad/invalid requests, or missing
  credentials.
- If the primary model still fails and a configured secondary model is
  available (and its provider key is configured), attempts the fallback model
  once.
- Sanitizes error messages so raw secrets or stack traces never reach clients.

Limitation:
- This MVP intentionally avoids a distributed circuit breaker. Each failing
  request pays the bounded retry + fallback latency.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Callable, Coroutine, Dict, List, Optional

from app.core.config import MODEL_CATALOG, Settings
from app.schemas.chat import ChatMessage, TokenUsage

logger = logging.getLogger(__name__)


class GatewayLLMError(Exception):
    """Sanitized exception raised when LLM execution fails."""

    def __init__(
        self,
        message: str,
        status_code: int = 502,
        error_type: str = "provider_error",
        retry_count: int = 0,
        primary_model_failed: Optional[str] = None,
        primary_error: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_type = error_type
        self.retry_count = retry_count
        self.primary_model_failed = primary_model_failed
        self.primary_error = primary_error


@dataclass(frozen=True)
class LLMCallResult:
    """Normalized result returned by `LLMService.complete`."""

    content: str
    model: str
    provider: str
    usage: TokenUsage
    fallback_used: bool = False
    retry_count: int = 0
    primary_model_failed: Optional[str] = None
    primary_error: Optional[str] = None


def is_retryable_error(exc: Exception) -> bool:
    """Decide whether a provider exception is transient and safe to retry."""
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError)):
        return True

    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        if status_code in (408, 429, 500, 502, 503, 504):
            return True
        if status_code in (400, 401, 403, 404, 422):
            return False

    name = exc.__class__.__name__.lower()
    non_retryable_markers = (
        "authenticationerror",
        "badrequesterror",
        "invalidrequesterror",
        "permissiondeniederror",
        "notfounderror",
        "unprocessableentityerror",
    )
    if any(marker in name for marker in non_retryable_markers):
        return False

    retryable_markers = (
        "timeout",
        "ratelimit",
        "serviceunavailable",
        "apiconnection",
        "internalservererror",
        "badgateway",
        "temporarily",
    )
    if any(marker in name for marker in retryable_markers):
        return True

    return False


def _sanitize_error_message(exc: Exception) -> str:
    """Produce a short, safe error summary without leaking API keys or traces."""
    status_code = getattr(exc, "status_code", None)
    name = exc.__class__.__name__
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return "Upstream provider request timed out."
    if status_code == 401:
        return "Upstream provider rejected credentials (401)."
    if status_code == 403:
        return "Upstream provider denied access (403)."
    if status_code == 429:
        return "Upstream provider rate limit exceeded (429)."
    if status_code in (400, 422):
        return f"Upstream provider rejected the request ({status_code})."
    if isinstance(status_code, int) and status_code >= 500:
        return f"Upstream provider server error ({status_code})."
    return f"Upstream provider call failed ({name})."


def _error_http_status(exc: Exception) -> int:
    status_code = getattr(exc, "status_code", None)
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return 504
    if status_code in (400, 422):
        return 400
    if status_code == 429:
        return 429
    return 502


def _extract_content_and_usage(response: Any) -> tuple[str, TokenUsage]:
    """Normalize a LiteLLM response object or dict into `(content, TokenUsage)`."""
    if isinstance(response, dict):
        choices = response.get("choices") or []
        content = choices[0]["message"]["content"] if choices else ""
        usage_raw = response.get("usage")
    else:
        choices = getattr(response, "choices", None) or []
        content = choices[0].message.content if choices else ""
        usage_raw = getattr(response, "usage", None)

    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None

    if usage_raw is not None:
        if isinstance(usage_raw, dict):
            input_tokens = usage_raw.get("prompt_tokens")
            output_tokens = usage_raw.get("completion_tokens")
            total_tokens = usage_raw.get("total_tokens")
        else:
            input_tokens = getattr(usage_raw, "prompt_tokens", None)
            output_tokens = getattr(usage_raw, "completion_tokens", None)
            total_tokens = getattr(usage_raw, "total_tokens", None)

    if total_tokens is None and input_tokens is not None and output_tokens is not None:
        total_tokens = input_tokens + output_tokens

    return str(content or ""), TokenUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
    )


async def _default_litellm_caller(**kwargs: Any) -> Any:
    """Default async caller wrapping `litellm.acompletion`."""
    import litellm

    litellm.drop_params = True
    return await litellm.acompletion(**kwargs)


CompletionCaller = Callable[..., Coroutine[Any, Any, Any]]


class LLMService:
    """Executes chat completions with timeout, bounded retry, and fallback."""

    def __init__(
        self,
        settings: Settings,
        caller: Optional[CompletionCaller] = None,
    ) -> None:
        self.settings = settings
        self._caller: CompletionCaller = caller or _default_litellm_caller

    def _api_key_for_provider(self, provider: str) -> Optional[str]:
        if provider == "openai":
            return self.settings.openai_api_key
        if provider == "gemini":
            return self.settings.gemini_api_key
        return None

    async def _call_once(
        self,
        model_id: str,
        provider: str,
        messages: List[ChatMessage],
        temperature: Optional[float],
        max_tokens: Optional[int],
    ) -> LLMCallResult:
        api_key = self._api_key_for_provider(provider)
        if not api_key:
            raise GatewayLLMError(
                message=(
                    f"Provider '{provider}' is not configured. "
                    f"Set {MODEL_CATALOG[model_id].api_key_env} in your environment."
                ),
                status_code=503,
                error_type="missing_credentials",
            )

        kwargs: Dict[str, Any] = {
            "model": model_id,
            "messages": [m.model_dump() for m in messages],
            "api_key": api_key,
            "timeout": self.settings.request_timeout_seconds,
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        raw_response = await asyncio.wait_for(
            self._caller(**kwargs),
            timeout=self.settings.request_timeout_seconds,
        )
        content, usage = _extract_content_and_usage(raw_response)
        return LLMCallResult(
            content=content,
            model=model_id,
            provider=provider,
            usage=usage,
        )

    async def _call_with_retry(
        self,
        model_id: str,
        provider: str,
        messages: List[ChatMessage],
        temperature: Optional[float],
        max_tokens: Optional[int],
    ) -> tuple[Optional[LLMCallResult], int, Optional[Exception]]:
        """Attempt a model call with bounded exponential backoff on transient errors."""
        max_retries = self.settings.max_retries
        retries_used = 0
        last_exc: Optional[Exception] = None

        for attempt in range(max_retries + 1):
            try:
                result = await self._call_once(
                    model_id=model_id,
                    provider=provider,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                return result, retries_used, None
            except GatewayLLMError as exc:
                # Missing credentials are non-retryable, but may still fall back.
                return None, retries_used, exc
            except Exception as exc:
                last_exc = exc
                if attempt < max_retries and is_retryable_error(exc):
                    retries_used += 1
                    delay = min(
                        self.settings.retry_base_delay_seconds * (2**attempt),
                        self.settings.retry_max_delay_seconds,
                    )
                    logger.warning(
                        "Transient error calling %s (attempt %d/%d): %s. Retrying in %.2fs.",
                        model_id,
                        attempt + 1,
                        max_retries + 1,
                        _sanitize_error_message(exc),
                        delay,
                    )
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                break

        return None, retries_used, last_exc

    async def complete(
        self,
        primary_model: str,
        fallback_model: Optional[str],
        messages: List[ChatMessage],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> LLMCallResult:
        """Execute a completion against the primary model, falling back if configured."""
        primary_cfg = MODEL_CATALOG[primary_model]
        primary_result, retry_count, primary_exc = await self._call_with_retry(
            model_id=primary_cfg.model_id,
            provider=primary_cfg.provider,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if primary_result is not None:
            return LLMCallResult(
                content=primary_result.content,
                model=primary_result.model,
                provider=primary_result.provider,
                usage=primary_result.usage,
                fallback_used=False,
                retry_count=retry_count,
            )

        assert primary_exc is not None
        primary_reason = (
            primary_exc.message
            if isinstance(primary_exc, GatewayLLMError)
            else _sanitize_error_message(primary_exc)
        )

        # Do not fall back on invalid request errors (400/422) from the client prompt itself.
        status_code = getattr(primary_exc, "status_code", None)
        can_try_fallback = (
            fallback_model is not None
            and fallback_model in MODEL_CATALOG
            and fallback_model != primary_model
            and status_code not in (400, 422)
        )

        if can_try_fallback:
            assert fallback_model is not None
            fallback_cfg = MODEL_CATALOG[fallback_model]
            if self.settings.is_provider_configured(fallback_cfg.provider):
                logger.warning(
                    "Primary model %s failed (%s). Attempting fallback model %s.",
                    primary_model,
                    primary_reason,
                    fallback_model,
                )
                try:
                    fb_result = await self._call_once(
                        model_id=fallback_cfg.model_id,
                        provider=fallback_cfg.provider,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                    return LLMCallResult(
                        content=fb_result.content,
                        model=fb_result.model,
                        provider=fb_result.provider,
                        usage=fb_result.usage,
                        fallback_used=True,
                        retry_count=retry_count,
                        primary_model_failed=primary_model,
                        primary_error=primary_reason,
                    )
                except Exception as fb_exc:
                    fb_reason = (
                        fb_exc.message
                        if isinstance(fb_exc, GatewayLLMError)
                        else _sanitize_error_message(fb_exc)
                    )
                    raise GatewayLLMError(
                        message=(
                            f"All configured providers failed. "
                            f"Primary ({primary_model}): {primary_reason} "
                            f"Fallback ({fallback_model}): {fb_reason}"
                        ),
                        status_code=502,
                        error_type="all_providers_failed",
                        retry_count=retry_count,
                        primary_model_failed=primary_model,
                        primary_error=primary_reason,
                    ) from None

        if isinstance(primary_exc, GatewayLLMError):
            raise GatewayLLMError(
                message=primary_exc.message,
                status_code=primary_exc.status_code,
                error_type=primary_exc.error_type,
                retry_count=retry_count,
                primary_model_failed=primary_model,
                primary_error=primary_reason,
            ) from None

        raise GatewayLLMError(
            message=primary_reason,
            status_code=_error_http_status(primary_exc),
            error_type="provider_error",
            retry_count=retry_count,
            primary_model_failed=primary_model,
            primary_error=primary_reason,
        ) from None
