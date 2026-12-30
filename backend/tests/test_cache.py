"""Unit tests for cache key scoping, similarity threshold, and TTL expiration."""

from __future__ import annotations

import asyncio
import time

from app.schemas.chat import ChatMessage
from app.services.cache_service import (
    SemanticCacheService,
    build_cache_scope_key,
    is_cache_eligible,
    normalize_prompt,
)
from app.services.embedding_service import HashEmbeddingProvider


def test_normalize_prompt_collapses_whitespace_and_case() -> None:
    assert normalize_prompt("  What   is\n  FastAPI?  ") == "what is fastapi?"


def test_cache_scope_key_isolates_tenant_model_system_and_params() -> None:
    base = build_cache_scope_key("key_a", "auto|gpt-4o-mini", "be concise", 0.2, 200)
    diff_tenant = build_cache_scope_key("key_b", "auto|gpt-4o-mini", "be concise", 0.2, 200)
    diff_model = build_cache_scope_key("key_a", "auto|gpt-4o", "be concise", 0.2, 200)
    diff_system = build_cache_scope_key("key_a", "auto|gpt-4o-mini", "be verbose", 0.2, 200)
    diff_temp = build_cache_scope_key("key_a", "auto|gpt-4o-mini", "be concise", 0.8, 200)
    diff_tokens = build_cache_scope_key("key_a", "auto|gpt-4o-mini", "be concise", 0.2, 500)

    assert len({base, diff_tenant, diff_model, diff_system, diff_temp, diff_tokens}) == 6


def test_multi_turn_conversation_is_not_cache_eligible() -> None:
    multi_turn = [
        ChatMessage(role="user", content="Hi"),
        ChatMessage(role="assistant", content="Hello!"),
        ChatMessage(role="user", content="What did I just say?"),
    ]
    assert is_cache_eligible(multi_turn) is False

    single_turn_with_system = [
        ChatMessage(role="system", content="You are helpful."),
        ChatMessage(role="user", content="Explain Redis."),
    ]
    assert is_cache_eligible(single_turn_with_system) is True


def test_semantic_cache_hit_and_miss_with_threshold() -> None:
    async def run() -> None:
        cache = SemanticCacheService(
            embedding_provider=HashEmbeddingProvider(dimensions=256),
            enabled=True,
            ttl_seconds=60,
            similarity_threshold=0.75,
        )
        scope = build_cache_scope_key("key_a", "auto|gpt-4o-mini", "", None, None)
        stored_msgs = [ChatMessage(role="user", content="Explain how Redis caching works")]
        payload = {"content": "Redis stores key-value pairs in memory.", "model": "gpt-4o-mini", "provider": "openai"}

        await cache.store(scope, stored_msgs, payload)

        # Exact normalized match hits.
        exact = await cache.lookup(scope, [ChatMessage(role="user", content="explain how redis caching works")])
        assert exact.hit is True
        assert exact.similarity == 1.0

        # Similar phrasing hits with similarity >= threshold.
        similar = await cache.lookup(scope, [ChatMessage(role="user", content="Explain how Redis caching works please")])
        assert similar.hit is True
        assert similar.similarity is not None and similar.similarity >= 0.75

        # Unrelated prompt misses.
        unrelated = await cache.lookup(scope, [ChatMessage(role="user", content="Bake a chocolate sourdough cake")])
        assert unrelated.hit is False

        # Different scope misses even for identical prompt.
        other_scope = build_cache_scope_key("key_other", "auto|gpt-4o-mini", "", None, None)
        cross_tenant = await cache.lookup(other_scope, stored_msgs)
        assert cross_tenant.hit is False

    asyncio.run(run())


def test_semantic_cache_respects_ttl() -> None:
    async def run() -> None:
        cache = SemanticCacheService(
            embedding_provider=HashEmbeddingProvider(dimensions=128),
            enabled=True,
            ttl_seconds=1,
            similarity_threshold=0.80,
        )
        scope = "scope_ttl"
        msgs = [ChatMessage(role="user", content="What is Docker?")]
        await cache.store(scope, msgs, {"content": "A container platform.", "model": "gpt-4o-mini", "provider": "openai"})

        # Simulate expiration by shifting entry timestamp into the past.
        cache._entries[0].expires_at = time.time() - 5
        result = await cache.lookup(scope, msgs)
        assert result.hit is False

    asyncio.run(run())
