# Interview Guide

## 30-Second Pitch
"I built Smart LLM Gateway — a centralized FastAPI gateway that sits between
apps and multiple LLM providers via LiteLLM. It handles API key auth, atomic
Redis Lua rate limiting, rule-based auto routing, semantic caching, bounded
retries with provider fallback, and SQLite usage/cost tracking, all surfaced in
a Next.js dashboard."

## Likely Interview Questions

**1. Why use a Lua script in Redis for rate limiting?**
A naive `GET` then `INCR` has a race condition under concurrent requests.
Running the sliding-window check and `ZADD` inside a Redis Lua script makes it
atomic in a single network round-trip.

**2. How do you prevent semantic cache poisoning / wrong answers?**
I include tenant scope, model/routing policy, system prompt, temperature, and
`max_tokens` in the cache scope key, skip multi-turn conversations, enforce a
TTL, and compare cosine similarity against a configurable threshold (default
`0.85`). Vectors are computed via `sentence-transformers` (`all-MiniLM-L6-v2`)
by default (with an explicitly logged `hash` n-gram fallback for offline dev),
and are currently stored process-locally. Hit rate is computed strictly as
`hits / (hits + misses)` so bypassed requests never skew the metric.

**3. Which errors should you retry, and which should you NOT retry?**
Retry transient errors (`TimeoutError`, HTTP `429`, `5xx`). Do **not** retry
authentication errors (`401`/`403`) or bad requests (`400`/`422`) — retrying
them wastes time and money.

**4. How do you avoid leaking secrets?**
Keys are loaded from environment variables, compared with `hmac.compare_digest`,
hashed before being used as cache/rate-limit scope IDs, never returned by admin
APIs, and provider error messages are sanitized before returning to clients.

**5. What would you change for production scale?**
Move semantic vectors to a shared vector store (Redis Stack / pgvector), replace
SQLite with PostgreSQL, add per-tenant virtual keys and budgets, add a
three-state circuit breaker to stop hammering failing providers, and add
OpenTelemetry tracing.
