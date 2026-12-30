# Design Decisions & Trade-offs

## Why LiteLLM?
- **Choice:** Use `litellm.acompletion` behind a thin `LLMService` wrapper.
- **Benefit:** One consistent call shape across OpenAI, Gemini, and additional providers.
- **Trade-off:** Adds a dependency and hides low-level HTTP details; worth it to avoid hand-maintaining provider SDKs.

## Why Redis + In-Process Vector Index?
- **Choice:** Redis for exact-match caching, counters, and atomic Lua RPM rate limiting; an encapsulated Python vector list for cosine similarity.
- **Benefit:** Works with standard `redis:7-alpine` (no Redis Stack module required) while still implementing real semantic similarity.
- **Trade-off:** Semantic vectors are **single-process** and not shared across multiple backend replicas. Documented explicitly in code and the UI.

## Why `sentence-transformers` with a `hash` Fallback?
- **Choice:** Use `all-MiniLM-L6-v2` by default for real neural embeddings, behind an `EmbeddingProvider` interface, with a deterministic n-gram `HashEmbeddingProvider` fallback.
- **Benefit:** Real semantic caching when ML dependencies are available; fast offline unit tests and lightweight Docker runs without multi-GB downloads.
- **Trade-off:** The `hash` fallback only measures token/n-gram overlap, not true semantic synonymy.

## Why Rule-Based Routing?
- **Choice:** Simple ordered keyword rules in `router_service.py` mapping to `coding`, `reasoning`, or `general`.
- **Benefit:** 100% deterministic, explainable in interviews, zero extra latency or LLM calls.
- **Trade-off:** Cannot perfectly judge subtle task complexity.

## Why SQLite?
- **Choice:** Synchronous SQLAlchemy 2.x + SQLite (`RequestLog` table).
- **Benefit:** Zero external database setup for an MVP; easy to inspect and reset.
- **Trade-off:** Not suitable for high-concurrency multi-writer production deployments (PostgreSQL would be the next step).
