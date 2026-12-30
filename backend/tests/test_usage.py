"""Unit tests for centralized cost calculation and rate limiting."""

from __future__ import annotations

import asyncio

from sqlalchemy.orm import Session

from app.services.rate_limit_service import RateLimitService
from app.services.usage_service import (
    RequestRecordInput,
    calculate_estimated_cost_usd,
    get_metrics_summary,
    record_request_log,
)


def test_cost_calculation_for_known_model() -> None:
    # gpt-4o-mini: $0.15 / 1M input, $0.60 / 1M output
    cost = calculate_estimated_cost_usd("gpt-4o-mini", input_tokens=1000, output_tokens=500)
    assert cost == round((1000 / 1_000_000) * 0.15 + (500 / 1_000_000) * 0.60, 8)


def test_cost_calculation_returns_none_when_tokens_or_model_missing() -> None:
    assert calculate_estimated_cost_usd("gpt-4o-mini", None, 100) is None
    assert calculate_estimated_cost_usd("gpt-4o-mini", 100, None) is None
    assert calculate_estimated_cost_usd("nonexistent-model", 100, 100) is None


def test_rate_limiter_allows_up_to_limit_then_blocks() -> None:
    async def run() -> None:
        limiter = RateLimitService(requests_per_minute=2, window_seconds=60, redis_client=None)
        first = await limiter.check("key_abc")
        second = await limiter.check("key_abc")
        third = await limiter.check("key_abc")

        assert first.allowed is True and first.remaining == 1
        assert second.allowed is True and second.remaining == 0
        assert third.allowed is False and third.retry_after_seconds >= 1

        # Different API key scope has its own independent limit.
        other = await limiter.check("key_xyz")
        assert other.allowed is True

    asyncio.run(run())


def test_cache_hit_rate_excludes_bypassed_and_unlooked_up_failures(test_db) -> None:
    def _record(
        db: Session,
        request_id: str,
        *,
        cache_hit: bool,
        cache_status: str,
        success: bool,
    ) -> None:
        record_request_log(
            db,
            RequestRecordInput(
                request_id=request_id,
                tenant_scope="key_test",
                requested_model="auto",
                selected_model="gpt-4o-mini",
                provider="openai",
                routing_category="general",
                routing_reason="test",
                cache_hit=cache_hit,
                cache_status=cache_status,
                cache_similarity=1.0 if cache_hit else None,
                input_tokens=0 if cache_hit else (10 if success else None),
                output_tokens=0 if cache_hit else (5 if success else None),
                total_tokens=0 if cache_hit else (15 if success else None),
                estimated_cost_usd=0.0 if cache_hit else None,
                latency_ms=12.0,
                success=success,
            ),
        )

    with Session(test_db) as db:
        # 1 hit + 1 miss = 50.0% hit rate.
        _record(db, "r1", cache_hit=True, cache_status="hit", success=True)
        _record(db, "r2", cache_hit=False, cache_status="miss", success=True)
        # Bypassed successful request and failed request that never completed lookup:
        # neither should inflate cache_misses or dilute cache_hit_rate.
        _record(db, "r3", cache_hit=False, cache_status="bypassed", success=True)
        _record(db, "r4", cache_hit=False, cache_status="bypassed", success=False)

        summary = get_metrics_summary(db)
        assert summary.total_requests == 4
        assert summary.successful_requests == 3
        assert summary.failed_requests == 1
        assert summary.cache_hits == 1
        assert summary.cache_misses == 1
        assert summary.cache_bypassed == 2
        assert summary.cache_hit_rate == 0.5
