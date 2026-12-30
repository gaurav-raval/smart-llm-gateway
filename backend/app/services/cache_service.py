"""Basic semantic caching service.

How it works:
1. Build a cache namespace (`scope_key`) from:
   - tenant/API-key scope (non-reversible hash)
   - model / routing policy
   - system prompt (if present)
   - generation parameters (`temperature`, `max_tokens`)
2. Normalize the user prompt text and compute an embedding vector using the
   configured `EmbeddingProvider`.
3. Look for eligible cached entries in the same `scope_key`:
   - First check Redis for an exact normalized-prompt hash hit (fast path).
   - Then compare cosine similarity against stored vectors inside our
     encapsulated single-process vector index (checking TTL expiration).
4. If the best similarity score >= `similarity_threshold`, return a cache hit.
5. Otherwise, return a cache miss so the gateway calls the LLM and stores the
   result back into the cache.

Important limitation (documented honestly):
- Plain Redis key-value storage does NOT provide vector similarity search
  without the Redis Stack / RediSearch module. For this MVP, Redis stores
  exact-match entries and cache hit/miss counters, while the semantic vector
  similarity index is kept in-process in Python memory. That works cleanly for
  a single gateway process, but would NOT share semantic vectors across
  multiple replicas.
- Semantic similarity can occasionally return an answer to a slightly
  different question. Tuning `CACHE_SIMILARITY_THRESHOLD` (default `0.85`)
  balances hit rate against false positives.
- Multi-turn conversations (more than one user/assistant turn) are skipped by
  default so we never return a stale answer without full conversation context.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np

from app.schemas.chat import ChatMessage
from app.services.embedding_service import EmbeddingProvider, cosine_similarity

logger = logging.getLogger(__name__)

_WHITESPACE_RE = re.compile(r"\s+")

_CACHE_STATS_KEY = "smartgw:cache:stats"
_EXACT_PREFIX = "smartgw:cache:exact:"


def normalize_prompt(text: str) -> str:
    """Lowercase, strip, and collapse repeated whitespace for cache matching."""
    return _WHITESPACE_RE.sub(" ", text.strip().lower())


def is_cache_eligible(messages: List[ChatMessage]) -> bool:
    """Return True if a request is safe and simple enough to cache.

    For the MVP, we only cache single-turn user prompts (optionally preceded
    by one or more system messages). Multi-turn conversations are bypassed
    to avoid returning a cached answer out of context.
    """
    non_system = [m for m in messages if m.role != "system"]
    if len(non_system) != 1:
        return False
    return non_system[0].role == "user"


def extract_system_prompt(messages: List[ChatMessage]) -> str:
    """Concatenate any system messages so they are included in cache scope."""
    return "\n".join(normalize_prompt(m.content) for m in messages if m.role == "system")


def extract_user_prompt(messages: List[ChatMessage]) -> str:
    """Return the normalized single-turn user prompt."""
    for message in reversed(messages):
        if message.role == "user":
            return normalize_prompt(message.content)
    return normalize_prompt(messages[-1].content)


def build_cache_scope_key(
    tenant_scope: str,
    model_policy: str,
    system_prompt: str,
    temperature: Optional[float],
    max_tokens: Optional[int],
) -> str:
    """Build a deterministic SHA-256 scope key isolating cache entries.

    Two requests can only match semantically if they share the exact same
    tenant scope, selected model/routing policy, system prompt, temperature,
    and max_tokens.
    """
    payload = {
        "tenant_scope": tenant_scope,
        "model_policy": model_policy,
        "system_prompt": system_prompt,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]


def build_exact_cache_key(scope_key: str, normalized_prompt: str) -> str:
    """Build a Redis key for exact-match lookup inside a scope."""
    prompt_hash = hashlib.sha256(normalized_prompt.encode("utf-8")).hexdigest()[:24]
    return f"{_EXACT_PREFIX}{scope_key}:{prompt_hash}"


@dataclass
class _VectorEntry:
    scope_key: str
    normalized_prompt: str
    vector: np.ndarray
    payload: Dict[str, Any]
    expires_at: float


@dataclass(frozen=True)
class CacheLookupResult:
    """Outcome of checking the semantic cache."""

    hit: bool
    payload: Optional[Dict[str, Any]] = None
    similarity: Optional[float] = None
    match_type: Optional[str] = None  # "exact" | "semantic" | None


class SemanticCacheService:
    """Exact (Redis) + semantic cosine-similarity (in-process vector index) cache."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        redis_client: Any = None,
        enabled: bool = True,
        ttl_seconds: int = 3600,
        similarity_threshold: float = 0.85,
        max_entries: int = 500,
    ) -> None:
        self.embedding_provider = embedding_provider
        self.redis_client = redis_client
        self.enabled = enabled
        self.ttl_seconds = ttl_seconds
        self.similarity_threshold = similarity_threshold
        self.max_entries = max_entries

        # Single-process vector index for semantic similarity matching.
        self._entries: List[_VectorEntry] = []

        # Local fallback counters used when Redis is not connected.
        self._local_hits = 0
        self._local_misses = 0
        self._local_bypassed = 0

    def _evict_expired(self, now: Optional[float] = None) -> None:
        current = now if now is not None else time.time()
        self._entries = [entry for entry in self._entries if entry.expires_at > current]

    async def _increment_stat(self, field: str) -> None:
        if field == "hits":
            self._local_hits += 1
        elif field == "misses":
            self._local_misses += 1
        elif field == "bypassed":
            self._local_bypassed += 1

        if self.redis_client is not None:
            try:
                await self.redis_client.hincrby(_CACHE_STATS_KEY, field, 1)
            except Exception as exc:
                logger.warning("Redis cache stat update failed (%s).", exc.__class__.__name__)

    async def record_bypass(self) -> None:
        """Record a request that bypassed the cache (disabled or ineligible)."""
        await self._increment_stat("bypassed")

    async def lookup(
        self,
        scope_key: str,
        messages: List[ChatMessage],
    ) -> CacheLookupResult:
        """Check Redis exact cache and then the semantic vector index."""
        if not self.enabled or not is_cache_eligible(messages):
            await self._increment_stat("bypassed")
            return CacheLookupResult(hit=False)

        normalized_prompt = extract_user_prompt(messages)

        # 1. Fast path: exact match in Redis (if Redis is connected).
        if self.redis_client is not None:
            exact_key = build_exact_cache_key(scope_key, normalized_prompt)
            try:
                raw = await self.redis_client.get(exact_key)
                if raw:
                    payload = json.loads(raw)
                    await self._increment_stat("hits")
                    return CacheLookupResult(
                        hit=True,
                        payload=payload,
                        similarity=1.0,
                        match_type="exact",
                    )
            except Exception as exc:
                logger.warning("Redis exact cache read failed (%s).", exc.__class__.__name__)

        # 2. Semantic path: cosine similarity search over in-process vectors.
        self._evict_expired()
        query_vector = self.embedding_provider.embed(normalized_prompt)

        best_score = -1.0
        best_entry: Optional[_VectorEntry] = None
        for entry in self._entries:
            if entry.scope_key != scope_key:
                continue
            score = cosine_similarity(query_vector, entry.vector)
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry is not None and best_score >= self.similarity_threshold:
            await self._increment_stat("hits")
            return CacheLookupResult(
                hit=True,
                payload=best_entry.payload,
                similarity=round(best_score, 4),
                match_type="exact" if best_entry.normalized_prompt == normalized_prompt else "semantic",
            )

        await self._increment_stat("misses")
        return CacheLookupResult(hit=False)

    async def store(
        self,
        scope_key: str,
        messages: List[ChatMessage],
        payload: Dict[str, Any],
    ) -> None:
        """Store an eligible LLM response in both Redis (exact) and the vector index."""
        if not self.enabled or not is_cache_eligible(messages):
            return

        normalized_prompt = extract_user_prompt(messages)
        expires_at = time.time() + self.ttl_seconds

        # Store exact entry in Redis with TTL.
        if self.redis_client is not None:
            exact_key = build_exact_cache_key(scope_key, normalized_prompt)
            try:
                await self.redis_client.set(
                    exact_key,
                    json.dumps(payload),
                    ex=self.ttl_seconds,
                )
            except Exception as exc:
                logger.warning("Redis exact cache write failed (%s).", exc.__class__.__name__)

        # Store vector entry in-process with bounded size (FIFO eviction).
        self._evict_expired()
        vector = self.embedding_provider.embed(normalized_prompt)

        # Replace existing entry for the exact same scope + prompt.
        self._entries = [
            e
            for e in self._entries
            if not (e.scope_key == scope_key and e.normalized_prompt == normalized_prompt)
        ]
        self._entries.append(
            _VectorEntry(
                scope_key=scope_key,
                normalized_prompt=normalized_prompt,
                vector=vector,
                payload=payload,
                expires_at=expires_at,
            )
        )
        if len(self._entries) > self.max_entries:
            self._entries = self._entries[-self.max_entries :]

    async def get_stats(self) -> Dict[str, Any]:
        """Return cache statistics and active configuration for the admin API."""
        self._evict_expired()
        hits = self._local_hits
        misses = self._local_misses
        bypassed = self._local_bypassed
        backend = "in-memory-vector"

        if self.redis_client is not None:
            backend = "redis-exact + in-process-vector"
            try:
                raw_stats = await self.redis_client.hgetall(_CACHE_STATS_KEY)
                if raw_stats:
                    hits = int(raw_stats.get("hits", hits))
                    misses = int(raw_stats.get("misses", misses))
                    bypassed = int(raw_stats.get("bypassed", bypassed))
            except Exception as exc:
                logger.warning("Redis cache stats read failed (%s).", exc.__class__.__name__)

        total_lookups = hits + misses
        hit_rate = round(hits / total_lookups, 4) if total_lookups > 0 else 0.0

        return {
            "enabled": self.enabled,
            "backend": backend,
            "embedding_provider": self.embedding_provider.name,
            "embedding_model": self.embedding_provider.model_name,
            "similarity_threshold": self.similarity_threshold,
            "ttl_seconds": self.ttl_seconds,
            "entry_count": len(self._entries),
            "hits": hits,
            "misses": misses,
            "bypassed": bypassed,
            "hit_rate": hit_rate,
            "note": (
                "Semantic vector search runs in-process (single-worker MVP limitation). "
                "Exact-match entries and counters use Redis when connected."
            ),
        }
