"""End-to-end API integration tests using mocked LLM responses (no paid keys needed)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.embedding_service import HashEmbeddingProvider
from app.services.llm_service import LLMService


def _build_client(test_settings: Settings, caller: Any, redis_client: Any = None) -> TestClient:
    app = create_app(
        settings=test_settings,
        redis_client=redis_client,
        llm_service=LLMService(settings=test_settings, caller=caller),
        embedding_provider=HashEmbeddingProvider(dimensions=256),
        auto_connect_redis=False,
    )
    return TestClient(app)


def _mock_response(content: str, prompt_tokens: int = 20, completion_tokens: int = 10) -> dict[str, Any]:
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def test_health_ready_and_models(test_settings: Settings, test_db: Any) -> None:
    async def caller(**kwargs: Any) -> dict[str, Any]:
        return _mock_response("unused")

    with _build_client(test_settings, caller) as client:
        assert client.get("/health").status_code == 200
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["database"] == "ok"

        models = client.get("/v1/models")
        assert models.status_code == 200
        ids = [m["model_id"] for m in models.json()["models"]]
        assert "gpt-4o-mini" in ids
        assert "gemini/gemini-2.0-flash" in ids


def test_chat_auth_required(test_settings: Settings, test_db: Any) -> None:
    async def caller(**kwargs: Any) -> dict[str, Any]:
        return _mock_response("unused")

    with _build_client(test_settings, caller) as client:
        res_missing = client.post(
            "/v1/chat/completions",
            json={"model": "auto", "messages": [{"role": "user", "content": "Hello"}]},
        )
        assert res_missing.status_code == 401

        res_bad = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer wrong-key"},
            json={"model": "auto", "messages": [{"role": "user", "content": "Hello"}]},
        )
        assert res_bad.status_code == 401


def test_cache_miss_then_hit_avoids_provider_call_and_updates_admin(
    test_settings: Settings,
    test_db: Any,
) -> None:
    calls: list[str] = []

    async def caller(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs["model"])
        return _mock_response("FastAPI is a modern Python web framework.")

    gw_headers = {"Authorization": f"Bearer {test_settings.gateway_api_key}"}
    admin_headers = {"Authorization": f"Bearer {test_settings.admin_api_key}"}

    with _build_client(test_settings, caller) as client:
        first = client.post(
            "/v1/chat/completions",
            headers=gw_headers,
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "Explain FastAPI briefly"}],
            },
        )
        assert first.status_code == 200
        first_body = first.json()
        assert first_body["cache_hit"] is False
        assert first_body["cache_status"] == "miss"
        assert first_body["routing_category"] == "coding"
        assert first_body["usage"]["total_tokens"] == 30
        assert first_body["estimated_cost_usd"] is not None
        assert len(calls) == 1

        # Second identical request must hit cache without calling provider again.
        second = client.post(
            "/v1/chat/completions",
            headers=gw_headers,
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "explain fastapi briefly"}],
            },
        )
        assert second.status_code == 200
        second_body = second.json()
        assert second_body["cache_hit"] is True
        assert second_body["cache_status"] == "hit"
        assert len(calls) == 1

        # Admin metrics reflect real stored SQLite rows.
        summary = client.get("/admin/metrics/summary", headers=admin_headers)
        assert summary.status_code == 200
        s = summary.json()
        assert s["total_requests"] == 2
        assert s["cache_hits"] == 1
        assert s["cache_misses"] == 1
        assert s["cache_bypassed"] == 0
        assert s["cache_hit_rate"] == 0.5
        assert s["total_tokens"] == 30

        logs = client.get("/admin/requests?limit=10&offset=0", headers=admin_headers)
        assert logs.status_code == 200
        assert logs.json()["total"] == 2
        assert len(logs.json()["items"]) == 2

        cache_stats = client.get("/admin/cache/stats", headers=admin_headers)
        assert cache_stats.status_code == 200
        assert cache_stats.json()["hits"] == 1

        # Admin endpoints reject missing/invalid admin key.
        assert client.get("/admin/metrics/summary").status_code == 401
        assert client.get("/admin/metrics/summary", headers=gw_headers).status_code == 401


def test_rate_limit_returns_429(test_settings: Settings, test_db: Any) -> None:
    async def caller(**kwargs: Any) -> dict[str, Any]:
        return _mock_response("ok")

    gw_headers = {"Authorization": f"Bearer {test_settings.gateway_api_key}"}

    with _build_client(test_settings, caller) as client:
        statuses = []
        for i in range(6):
            res = client.post(
                "/v1/chat/completions",
                headers=gw_headers,
                json={
                    "model": "gpt-4o-mini",
                    "cache_enabled": False,
                    "messages": [{"role": "user", "content": f"Prompt {i}"}],
                },
            )
            statuses.append(res.status_code)

        # test_settings.rate_limit_per_minute == 5
        assert statuses == [200, 200, 200, 200, 200, 429]
