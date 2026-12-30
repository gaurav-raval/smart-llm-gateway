# Beginner Code Tour

Read the codebase in this order to reverse-engineer it quickly:

1. **`backend/app/core/config.py`** — Start here to see every setting, the
   model allowlist (`MODEL_CATALOG`), and centralized pricing.
2. **`backend/app/schemas/chat.py`** — See the exact request and response JSON
   shapes.
3. **`backend/app/core/security.py`** — Learn how API keys are checked safely
   and hashed into `tenant_scope`.
4. **`backend/app/services/router_service.py`** — Read the whole-word keyword
   rules that power `"auto"` routing (`general`, `coding`, `reasoning`), with
   distinct default models configured in `config.py`.
5. **`backend/app/services/embedding_service.py`** — Understand the
   `EmbeddingProvider` interface (`sentence-transformers` default vs. explicit
   `hash` n-gram fallback) and cosine similarity.
6. **`backend/app/services/cache_service.py`** — Trace exact Redis lookup,
   scope keys (tenant/model/system prompt/temperature/max_tokens), TTL
   eviction, and process-local cosine similarity matching.
7. **`backend/app/services/rate_limit_service.py`** — See the atomic Redis Lua
   sliding-window limiter and in-memory fallback.
8. **`backend/app/services/llm_service.py`** — See how LiteLLM calls are
   wrapped with timeout, retry eligibility, exponential backoff, and fallback.
9. **`backend/app/services/usage_service.py`** & **`backend/app/db/models.py`**
   — See how costs are estimated, how `cache_status` (`hit`/`miss`/`bypassed`)
   keeps hit-rate accurate, and how SQLite rows are aggregated.
10. **`backend/app/api/chat.py`** — Now read the full pipeline in one place!
11. **`backend/app/main.py`** — See how FastAPI lifespan wires everything
    together cleanly.
12. **`frontend/lib/api.ts`** & **`frontend/app/page.tsx`** — See how the
    Next.js dashboard calls the backend with zero hardcoded numbers.
