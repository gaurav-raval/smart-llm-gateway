"""Unified chat completion endpoint: POST /v1/chat/completions."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_gateway_api_key
from app.db.session import get_db
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse, TokenUsage
from app.services.cache_service import (
    SemanticCacheService,
    build_cache_scope_key,
    extract_system_prompt,
    is_cache_eligible,
)
from app.services.llm_service import GatewayLLMError, LLMService
from app.services.rate_limit_service import RateLimitService
from app.services.router_service import UnsupportedModelError, route_request
from app.services.usage_service import (
    RequestRecordInput,
    calculate_estimated_cost_usd,
    record_request_log,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["chat"])


@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def create_chat_completion(
    payload: ChatCompletionRequest,
    request: Request,
    tenant_scope: str = Depends(require_gateway_api_key),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatCompletionResponse:
    """Process a unified chat request through the gateway pipeline.

    Lifecycle order:
    1. API key auth (dependency `require_gateway_api_key`)
    2. Redis sliding-window rate limit check
    3. Rule-based model routing (explicit allowlist or "auto")
    4. Semantic cache lookup (when enabled and eligible)
    5. LiteLLM provider call with timeout, bounded retry, and fallback
    6. Store eligible response in semantic cache
    7. Persist usage, latency, and estimated cost in SQLite
    8. Return normalized response to the client
    """
    started = time.perf_counter()
    request_id = f"req_{uuid.uuid4().hex[:16]}"
    request_label = (
        str(payload.metadata.get("label"))[:128]
        if payload.metadata and payload.metadata.get("label")
        else None
    )

    # 2. Rate limiting (HTTP 429 when exceeded).
    rate_limiter: RateLimitService = request.app.state.rate_limit_service
    rl = await rate_limiter.check(tenant_scope)
    if not rl.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Rate limit exceeded ({rl.limit} requests/minute). "
                f"Retry after {rl.retry_after_seconds} seconds."
            ),
            headers={
                "Retry-After": str(rl.retry_after_seconds),
                "X-RateLimit-Limit": str(rl.limit),
                "X-RateLimit-Remaining": str(rl.remaining),
            },
        )

    # 3. Rule-based routing / model allowlist validation.
    try:
        decision = route_request(payload.model, payload.messages, settings)
    except UnsupportedModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None

    # 4. Semantic cache lookup.
    cache_service: SemanticCacheService = request.app.state.cache_service
    effective_cache_enabled = (
        settings.cache_enabled if payload.cache_enabled is None else payload.cache_enabled
    )
    cache_allowed = effective_cache_enabled and is_cache_eligible(payload.messages)

    system_prompt = extract_system_prompt(payload.messages)
    scope_key = build_cache_scope_key(
        tenant_scope=tenant_scope,
        model_policy=f"{payload.model}|{decision.selected_model}",
        system_prompt=system_prompt,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
    )

    cache_status = "bypassed"
    if cache_allowed:
        cache_result = await cache_service.lookup(scope_key=scope_key, messages=payload.messages)
        if cache_result.hit and cache_result.payload is not None:
            latency_ms = (time.perf_counter() - started) * 1000.0
            cached = cache_result.payload
            cached_usage = TokenUsage(input_tokens=0, output_tokens=0, total_tokens=0)

            record_request_log(
                db,
                RequestRecordInput(
                    request_id=request_id,
                    tenant_scope=tenant_scope,
                    requested_model=payload.model,
                    selected_model=cached["model"],
                    provider=cached["provider"],
                    routing_category=decision.category,
                    routing_reason=decision.reason,
                    cache_hit=True,
                    cache_status="hit",
                    cache_similarity=cache_result.similarity,
                    input_tokens=0,
                    output_tokens=0,
                    total_tokens=0,
                    estimated_cost_usd=0.0,
                    latency_ms=latency_ms,
                    success=True,
                    fallback_used=False,
                    retry_count=0,
                    request_label=request_label,
                ),
            )

            return ChatCompletionResponse(
                request_id=request_id,
                content=cached["content"],
                model=cached["model"],
                provider=cached["provider"],
                requested_model=payload.model,
                routing_category=decision.category,
                routing_reason=decision.reason,
                cache_hit=True,
                cache_status="hit",
                cache_similarity=cache_result.similarity,
                latency_ms=round(latency_ms, 2),
                usage=cached_usage,
                estimated_cost_usd=0.0,
                cost_is_estimate=True,
                fallback_used=False,
                retry_count=0,
            )
        cache_status = "miss"
    else:
        await cache_service.record_bypass()

    # 5. Call the LLM provider through LiteLLM (with retry & fallback).
    llm_service: LLMService = request.app.state.llm_service
    try:
        llm_result = await llm_service.complete(
            primary_model=decision.selected_model,
            fallback_model=decision.fallback_model,
            messages=payload.messages,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
        )
    except GatewayLLMError as exc:
        latency_ms = (time.perf_counter() - started) * 1000.0
        record_request_log(
            db,
            RequestRecordInput(
                request_id=request_id,
                tenant_scope=tenant_scope,
                requested_model=payload.model,
                selected_model=decision.selected_model,
                provider=decision.provider,
                routing_category=decision.category,
                routing_reason=decision.reason,
                cache_hit=False,
                cache_status=cache_status,
                cache_similarity=None,
                input_tokens=None,
                output_tokens=None,
                total_tokens=None,
                estimated_cost_usd=None,
                latency_ms=latency_ms,
                success=False,
                error_type=exc.error_type,
                error_message=exc.message,
                fallback_used=False,
                primary_model_failed=exc.primary_model_failed,
                primary_error=exc.primary_error,
                retry_count=exc.retry_count,
                request_label=request_label,
            ),
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "request_id": request_id,
                "error_type": exc.error_type,
                "message": exc.message,
            },
        ) from None

    # 6. Store eligible response in semantic cache.
    if cache_allowed:
        await cache_service.store(
            scope_key=scope_key,
            messages=payload.messages,
            payload={
                "content": llm_result.content,
                "model": llm_result.model,
                "provider": llm_result.provider,
            },
        )

    # 7. Calculate estimated cost and record durable usage row.
    latency_ms = (time.perf_counter() - started) * 1000.0
    estimated_cost = calculate_estimated_cost_usd(
        model_id=llm_result.model,
        input_tokens=llm_result.usage.input_tokens,
        output_tokens=llm_result.usage.output_tokens,
    )

    record_request_log(
        db,
        RequestRecordInput(
            request_id=request_id,
            tenant_scope=tenant_scope,
            requested_model=payload.model,
            selected_model=llm_result.model,
            provider=llm_result.provider,
            routing_category=decision.category,
            routing_reason=decision.reason,
            cache_hit=False,
            cache_status=cache_status,
            cache_similarity=None,
            input_tokens=llm_result.usage.input_tokens,
            output_tokens=llm_result.usage.output_tokens,
            total_tokens=llm_result.usage.total_tokens,
            estimated_cost_usd=estimated_cost,
            latency_ms=latency_ms,
            success=True,
            fallback_used=llm_result.fallback_used,
            primary_model_failed=llm_result.primary_model_failed,
            primary_error=llm_result.primary_error,
            retry_count=llm_result.retry_count,
            request_label=request_label,
        ),
    )

    return ChatCompletionResponse(
        request_id=request_id,
        content=llm_result.content,
        model=llm_result.model,
        provider=llm_result.provider,
        requested_model=payload.model,
        routing_category=decision.category,
        routing_reason=decision.reason,
        cache_hit=False,
        cache_status=cache_status,
        cache_similarity=None,
        latency_ms=round(latency_ms, 2),
        usage=llm_result.usage,
        estimated_cost_usd=estimated_cost,
        cost_is_estimate=True,
        fallback_used=llm_result.fallback_used,
        retry_count=llm_result.retry_count,
        primary_model_failed=llm_result.primary_model_failed,
        primary_error=llm_result.primary_error,
    )
