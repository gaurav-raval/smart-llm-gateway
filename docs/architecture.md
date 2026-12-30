# Architecture

Smart LLM Gateway is a single-process FastAPI service with clear separation
between HTTP routes, business logic services, database persistence, and a
Next.js developer dashboard.

## Component Map

| Component | File | Responsibility |
|---|---|---|
| Entrypoint | `backend/app/main.py` | Wires FastAPI lifespan, Redis, SQLite, services, CORS, and routers |
| Config & Pricing | `backend/app/core/config.py` | Pydantic settings, `MODEL_CATALOG` allowlist, centralized estimated pricing |
| Security | `backend/app/core/security.py` | Constant-time API key verification and non-reversible key hashing for scoping |
| Routes | `backend/app/api/*.py` | HTTP parsing, dependency injection, status codes |
| Router Service | `backend/app/services/router_service.py` | Rule-based `auto` classification (`coding`, `reasoning`, `general`) |
| Embedding Service | `backend/app/services/embedding_service.py` | `SentenceTransformer` (`all-MiniLM-L6-v2`) with explicit `HashEmbeddingProvider` fallback |
| Cache Service | `backend/app/services/cache_service.py` | Exact Redis cache + in-process cosine similarity vector search + stats |
| Rate Limiter | `backend/app/services/rate_limit_service.py` | Atomic Redis Lua sliding-window RPM limiter + in-memory fallback |
| LLM Service | `backend/app/services/llm_service.py` | LiteLLM calls with timeout, bounded retry, exponential backoff, and fallback |
| Usage Service | `backend/app/services/usage_service.py` | Cost estimation, SQLite persistence, and admin aggregation queries |
| Database | `backend/app/db/*.py` | SQLAlchemy 2.x engine/session and `RequestLog` ORM model |
| Frontend | `frontend/` | Next.js 14 dashboard (Overview, Playground, Requests, Cache, Providers) |

## Architectural Boundaries

This MVP deliberately omits Kubernetes, Celery queues, multi-region setups,
ML-based routing, distributed circuit breakers, and enterprise RBAC. Every
request executes synchronously along a single readable pipeline.
