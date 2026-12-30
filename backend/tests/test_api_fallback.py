"""Integration tests for provider fallback and Redis-backed rate limiting/cache."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.embedding_service import HashEmbeddingProvider
from app.services.llm_service import LLMService
from app.services.rate_limit_service import RateLimitService


class _ServiceDownError(Exception):
    def __init__(self) -> None:
        super().__init__("provider unavailable")
        self.status_code = 503


def test_api_fallback_recorded_in_response_and_admin(
    test_settings: Settings,
    test_db: Any,
) -> None:
    async def failing_primary_caller(**kwargs: Any) -> dict[str, Any]:
        if kwargs["model"] == "gpt-4o-mini":
            raise _ServiceDownError()
        return {
            "choices": [{"message": {"content": "Answered by fallback model."}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
        }

    app = create_app(
        settings=test_settings,
        redis_client=None,
        llm_service=LLMService(settings=test_settings, caller=failing_primary_caller),
        embedding_provider=HashEmbeddingProvider(dimensions=256),
        auto_connect_redis=False,
    )
    gw_headers = {"Authorization": f"Bearer {test_settings.gateway_api_key}"}
    admin_headers = {"Authorization": f"Bearer {test_settings.admin_api_key}"}

    with TestClient(app) as client:
        res = client.post(
            "/v1/chat/completions",
            headers=gw_headers,
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "Say hello"}],
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["fallback_used"] is True
        assert body["model"] == "gemini/gemini-2.0-flash"
        assert body["provider"] == "gemini"
        assert body["primary_model_failed"] == "gpt-4o-mini"

        models_metrics = client.get("/admin/metrics/models", headers=admin_headers)
        assert models_metrics.status_code == 200
        rows = models_metrics.json()["models"]
        assert len(rows) == 1
        assert rows[0]["selected_model"] == "gemini/gemini-2.0-flash"
        assert rows[0]["fallback_count"] == 1


def test_redis_lua_rate_limiter_with_fakeredis() -> None:
    fakeredis_aioredis = pytest.importorskip("fakeredis.aioredis")

    async def run() -> None:
        fake_redis = fakeredis_aioredis.FakeRedis(decode_responses=True)
        try:
            limiter = RateLimitService(
                requests_per_minute=2,
                window_seconds=60,
                redis_client=fake_redis,
            )
            r1 = await limiter.check("key_redis_1")
            r2 = await limiter.check("key_redis_1")
            r3 = await limiter.check("key_redis_1")

            assert r1.allowed is True and r1.backend == "redis" and r1.remaining == 1
            assert r2.allowed is True and r2.backend == "redis" and r2.remaining == 0
            assert r3.allowed is False and r3.backend == "redis" and r3.retry_after_seconds >= 1
        finally:
            await fake_redis.aclose()

    asyncio.run(run())
