# Request Lifecycle

This document traces a single `POST /v1/chat/completions` request from entry
to exit.

1. **Entry & Validation** — `backend/app/api/chat.py` (`create_chat_completion`)
   receives the JSON payload and validates it against `ChatCompletionRequest`
   in `backend/app/schemas/chat.py`.
2. **Authentication** — `require_gateway_api_key` in `backend/app/core/security.py`
   reads `Authorization: Bearer <key>` or `X-API-Key`, verifies it against
   `GATEWAY_API_KEY` using `hmac.compare_digest`, and returns a hashed
   `tenant_scope` (e.g., `key_a1b2c3d4e5f6`). Raw keys are never logged.
3. **Rate Limiting** — `RateLimitService.check(tenant_scope)` in
   `backend/app/services/rate_limit_service.py` runs an atomic Redis Lua
   sliding-window check. If over `RATE_LIMIT_PER_MINUTE`, returns `HTTP 429`
   with `Retry-After`.
4. **Routing** — `route_request(...)` in `backend/app/services/router_service.py`
   validates explicit models against `MODEL_CATALOG` or classifies `"auto"`
   prompts into `coding`, `reasoning`, or `general`.
5. **Semantic Cache Lookup** — `SemanticCacheService.lookup(...)` in
   `backend/app/services/cache_service.py`:
   - Builds a deterministic `scope_key` from tenant scope, model/routing policy,
     system prompt, `temperature`, and `max_tokens`.
   - Skips caching when disabled or multi-turn.
   - Checks Redis exact hash first, then cosine similarity against in-process
     embeddings.
   - On a **HIT**, skips the LLM call, records a `cache_hit=True` row with
     `estimated_cost_usd=0.0` in SQLite, and returns immediately.
6. **LLM Call (Cache Miss)** — `LLMService.complete(...)` in
   `backend/app/services/llm_service.py` calls `litellm.acompletion(...)`:
   - Applies `REQUEST_TIMEOUT_SECONDS`.
   - Retries only transient errors (timeouts, 429, 5xx) up to `MAX_RETRIES`
     with exponential backoff.
   - If primary fails (and it's not a 400/422 client error), calls the
     configured `FALLBACK_MODEL` once if its provider key is set.
   - Sanitizes all error messages before raising `GatewayLLMError`.
7. **Cache Store** — Successful eligible responses are written to both Redis
   (exact match with TTL) and the in-process vector index.
8. **Usage & Cost Recording** — `calculate_estimated_cost_usd(...)` computes
   an estimate from `MODEL_CATALOG`, and `record_request_log(...)` commits a
   `RequestLog` row to SQLite.
9. **Exit** — Returns a normalized `ChatCompletionResponse` JSON object with
   `request_id`, `model`, `provider`, `cache_status`, `latency_ms`, `usage`,
   `estimated_cost_usd`, `fallback_used`, and `retry_count`.
