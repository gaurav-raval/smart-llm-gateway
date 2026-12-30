# Smart LLM Gateway

A centralized FastAPI API gateway that provides a unified interface to multiple
LLM providers — with semantic caching, rule-based model routing, retry and
provider fallback, Redis rate limiting, SQLite usage tracking, and a Next.js
dashboard.

## Problem It Solves

Calling OpenAI, Gemini, and other LLM providers directly from every application
scatters API keys, duplicates retry and error-handling logic, wastes spend on
repeated prompts, and hides usage and cost. **Smart LLM Gateway** centralizes
all of these concerns behind one `POST /v1/chat/completions` endpoint.

## Architecture

```mermaid
flowchart TD
    Client[Client / Next.js Playground] --> API[FastAPI Gateway]
    API --> Auth[API Key Auth]
    Auth --> RL[Redis Lua Rate Limiter]
    RL --> Router[Rule-Based Model Router]
    Router --> Cache{Semantic Cache Lookup}
    Cache -->|HIT| Log[Record Usage in SQLite]
    Cache -->|MISS| LLM[LiteLLM Provider Call]
    LLM --> Retry[Bounded Retry / Fallback]
    Retry --> Store[Store in Cache]
    Store --> Log
    Log --> Resp[Normalized JSON Response]
    Dash[Next.js Admin Dashboard] -->|ADMIN_API_KEY| AdminAPI[Admin API /admin/*]
    AdminAPI --> SQLite[(SQLite)]
    AdminAPI --> Redis[(Redis)]
```

## Features

- **Unified LLM API** — `POST /v1/chat/completions`, `GET /v1/models`, `GET /health`, and `GET /ready` powered by LiteLLM.
- **Semantic Caching** — normalized prompt hashing (Redis exact tier) plus cosine similarity over embeddings (process-local vector index). Uses `sentence-transformers` (`all-MiniLM-L6-v2`) by default for real semantic similarity, with an explicit `hash` n-gram fallback for lightweight offline dev/tests. Preserves tenant, model/routing policy, system prompt, temperature, and `max_tokens` scoping, plus configurable TTL, similarity threshold, and per-request bypass.
- **Rule-Based Model Routing** — `"auto"` classifies prompts into `coding`, `reasoning`, or `general` using transparent whole-word rules with distinct configurable default models (`gemini/gemini-2.0-flash` for coding, `gpt-4o` for reasoning, `gpt-4o-mini` for general) and allowlist enforcement.
- **Reliability** — per-attempt timeout, bounded exponential-backoff retries for transient errors only (never retrying auth/400 errors), and secondary fallback model/provider with sanitized error messages.
- **Auth & Rate Limiting** — separate `GATEWAY_API_KEY` and `ADMIN_API_KEY` checks (constant-time comparison, never logged in full) plus an atomic Redis Lua sliding-window RPM limiter (`HTTP 429` with `Retry-After`) and in-memory dev fallback.
- **Usage & Estimated Cost Tracking** — durable SQLite history via SQLAlchemy 2.x, centralized pricing catalog, and protected `/admin/*` endpoints powering a Next.js + Tailwind dashboard (`Overview`, `Playground`, `Requests`, `Cache`, `Providers`).

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| Backend | Python 3.11+, FastAPI, Pydantic v2 | Async HTTP API, validation, and OpenAPI docs |
| LLM Layer | LiteLLM | Unified interface across OpenAI, Gemini, and other providers |
| Storage | SQLAlchemy 2.x + SQLite | Zero-setup durable request history |
| Cache / Limits | Redis + local vector index | Atomic Lua rate limits, exact cache, stats, and cosine search |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`) + `hash` fallback | Semantic similarity vectors with a lightweight offline option |
| Frontend | Next.js 14, TypeScript, Tailwind CSS, Recharts | Responsive playground and admin dashboard |
| Testing | Pytest + mocked LLM caller + `fakeredis[lua]` | Fast deterministic offline tests |

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── api/            # HTTP routes (chat, models, health, admin)
│   │   ├── core/           # Config, pricing catalog, API key auth, logging
│   │   ├── db/             # SQLAlchemy ORM model and session management
│   │   ├── schemas/        # Pydantic request/response schemas
│   │   ├── services/       # Router, embeddings, cache, rate limiter, LLM, usage
│   │   └── main.py         # FastAPI app entrypoint & lifespan wiring
│   ├── tests/              # Unit and API integration tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── app/                # Next.js App Router pages and styles
│   ├── components/         # Dashboard views & sidebar
│   ├── lib/                # Typed backend API client
│   ├── Dockerfile
│   └── package.json
├── docs/                   # Architecture, request lifecycle, design notes & code tour
├── docker-compose.yml
├── .env.example
└── README.md
```

## Quick Start

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

Update `GATEWAY_API_KEY`, `ADMIN_API_KEY`, and add at least one provider key (`OPENAI_API_KEY` or `GEMINI_API_KEY`) for live inference.

| Variable | Default / Example | Required? | Purpose |
|---|---|---|---|
| `GATEWAY_API_KEY` | `dev-gateway-key` | Override in `.env` | Protects `POST /v1/chat/completions` |
| `ADMIN_API_KEY` | `dev-admin-key` | Override in `.env` | Protects `/admin/*` endpoints |
| `OPENAI_API_KEY` | _(empty)_ | For OpenAI models | Enables `gpt-4o-mini` and `gpt-4o` |
| `GEMINI_API_KEY` | _(empty)_ | For Gemini models | Enables `gemini/gemini-2.0-flash` and `gemini/gemini-2.5-pro` |
| `REDIS_URL` | `redis://localhost:6379/0` | Optional | Exact cache, stats, and Lua RPM limiter (falls back in-memory) |
| `DATABASE_URL` | `sqlite:///./smart_llm_gateway.db` | Optional | SQLite database path |
| `CACHE_ENABLED` | `true` | Optional | Global semantic cache toggle |
| `CACHE_TTL_SECONDS` | `3600` | Optional | Cache entry expiration |
| `CACHE_SIMILARITY_THRESHOLD` | `0.85` | Optional | Minimum cosine similarity for a hit |
| `EMBEDDING_PROVIDER` | `sentence-transformers` | Optional | `sentence-transformers` or `hash` (lightweight fallback) |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Optional | Local embedding model name |
| `RATE_LIMIT_PER_MINUTE` | `30` | Optional | Max requests per minute per API key |
| `PRIMARY_MODEL` | `gpt-4o-mini` | Optional | Default primary model |
| `FALLBACK_MODEL` | `gemini/gemini-2.0-flash` | Optional | Secondary fallback model |
| `GENERAL_MODEL` | `gpt-4o-mini` | Optional | Model for `general` auto-routing |
| `CODING_MODEL` | `gemini/gemini-2.0-flash` | Optional | Model for `coding` auto-routing |
| `REASONING_MODEL` | `gpt-4o` | Optional | Model for `reasoning` auto-routing |
| `REQUEST_TIMEOUT_SECONDS` | `30` | Optional | Per-attempt upstream timeout |

**Limited mode:** The gateway starts cleanly with only one provider key (or zero keys for testing/UI inspection). Calls to an unconfigured provider return a sanitized `HTTP 503` response.

### 2. Run Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

### 3. Run Frontend

```bash
cd frontend
npm install
npm run dev
```

Dashboard & Playground: `http://localhost:3000`

### 4. Run with Docker Compose

```bash
docker compose up --build
```

Starts Redis, the FastAPI backend (`:8000`), and the Next.js frontend (`:3000`).

## Embedding Providers

- **`sentence-transformers` (default, recommended):** Uses `all-MiniLM-L6-v2` to generate neural embeddings so paraphrased prompts can hit the cache.
- **`hash` (lightweight fallback):** Uses deterministic n-gram feature hashing with cosine similarity — fast with no model downloads for offline dev/tests, but it only measures lexical/n-gram overlap and does **not** capture deep semantic meaning. If `sentence-transformers` cannot be loaded at startup, the gateway logs a warning and falls back to `hash`.

## Cache Hit-Rate Definition

Each request records `cache_status` (`hit`, `miss`, or `bypassed`):

```text
cache_hit_rate = cache_hits / (cache_hits + cache_misses)
```

Bypassed requests (cache disabled or multi-turn conversations) and failed requests that never completed a cache lookup are excluded from the denominator.

## API Examples

```bash
# Health & readiness
curl http://localhost:8000/health
curl http://localhost:8000/ready

# List configured models
curl http://localhost:8000/v1/models

# Chat completion with auto routing
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer dev-gateway-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "auto",
    "messages": [{"role": "user", "content": "Explain how Redis caching works"}],
    "cache_enabled": true
  }'

# Admin metrics summary
curl http://localhost:8000/admin/metrics/summary \
  -H "Authorization: Bearer dev-admin-key"
```

## Running Tests & Checks

All automated tests run offline with mocked provider responses (no paid API keys required):

```bash
# Backend tests (includes Redis Lua rate limiter via fakeredis)
cd backend
python -m pytest -v

# Frontend type check & production build
cd ../frontend
npx tsc --noEmit
npm run build
```

## Known Limitations

- Semantic vector search runs **process-locally** (single-worker); Redis stores exact-match entries, counters, and rate-limit windows.
- Single-tenant API key authentication (`GATEWAY_API_KEY` and `ADMIN_API_KEY`).
- No distributed circuit breaker — each failing request pays bounded retry + fallback latency.
- Multi-turn conversations are excluded from caching.
- Pricing in `MODEL_CATALOG` (`backend/app/core/config.py`) is an **estimate** and must be updated manually when providers change rates.
- Non-streaming responses only.

## Documentation

- [docs/code-tour.md](docs/code-tour.md) — recommended code reading order
- [docs/architecture.md](docs/architecture.md) — component responsibilities
- [docs/request-lifecycle.md](docs/request-lifecycle.md) — step-by-step request trace
- [docs/design-decisions.md](docs/design-decisions.md) — trade-offs and alternatives
- [docs/interview-guide.md](docs/interview-guide.md) — concise design explanations
