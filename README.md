# AI Supply Chain Disruption Predictor

Production-grade backend that continuously ingests supply-chain news, extracts disruption events,
predicts downstream risks and generates mitigation plans through a chain of single-responsibility
agents orchestrated with **LangGraph**.

## Stack
FastAPI · SQLAlchemy 2.x (async) · Alembic · PostgreSQL 15 + pgvector · Redis ·
SlowAPI · LangGraph · Pydantic V2 · structlog · httpx · JWT + bcrypt · Pytest · Docker

## High-level flow
```
client
  └─► FastAPI (v1)
        └─► LangGraph orchestrator
              ├─ News Ingestion Agent     (validate, normalize, dedupe, persist)
              ├─ Event Extraction Agent   (LLM → structured events)
              ├─ Risk Prediction Agent    (LLM → probability + reasoning + alerts)
              └─ Mitigation Planner Agent (LLM → strategies + recovery ETA)
                    │
                    ▼
        PostgreSQL (events, predictions, mitigations, alerts)
        Redis      (LLM response cache)
```

## Project layout
```
backend/
├── app/
│   ├── api/v1/            # Versioned HTTP routes
│   ├── agents/            # Single-responsibility agents
│   ├── orchestration/     # LangGraph state machine
│   ├── db/                # SQLAlchemy models + sessions + seeding
│   ├── middleware/        # Request-id, security headers, rate limiter, exception handler
│   ├── config/            # Settings (Pydantic) + structured logging
│   ├── services/          # Business logic: auth, cache, LLM, news providers
│   ├── schemas/           # Pydantic V2 request/response models (strict mode)
│   └── utils/             # Hashing, JWT, password helpers
├── alembic/               # Database migrations
├── docker/                # Dockerfile + docker-compose
└── tests/                 # Pytest suites
```

## API
| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/api/v1/health` | none | DB + Redis health probe |
| `POST` | `/api/v1/auth/register` | none | Create a user |
| `POST` | `/api/v1/auth/login` | none | Obtain a JWT |
| `POST` | `/api/v1/ingest-news` | Bearer | Manually push an article → full agent pipeline |
| `POST` | `/api/v1/predict-risk` | Bearer | Re-run risk + mitigation for an existing article/event |
| `POST` | `/api/v1/fetch-external-news` | Bearer | Pull articles from the configured provider (e.g. NewsAPI) synchronously |
| `POST` | `/api/v1/fetch-external-news-async` | Bearer | Enqueue an external fetch in the RQ worker; returns `{job_id}` |
| `GET` | `/api/v1/jobs/{job_id}` | Bearer | Poll job status / result |
| `GET` | `/api/v1/supply-alerts` | Bearer | Paginated alert feed with filters |
| `PATCH` | `/api/v1/supply-alerts/{alert_id}` | Bearer | Transition an alert (`open` → `acknowledged`/`resolved`/`dismissed`) |
| `GET` | `/api/v1/events/{event_id}/similar` | Bearer | Top-K semantically-nearest events (pgvector cosine distance) |

Every response uses the canonical envelope:
```json
{ "success": true, "data": { ... } }
{ "success": false, "error": { "code": "...", "message": "...", "details": {} } }
```

## Running locally

```bash
# 1. Configure
cp .env.example .env
# Fill SECRET_KEY (≥32 chars), NEWS_API_KEY, EMERGENT_LLM_KEY (or your own provider key)

# 2. Start Postgres + Redis (either docker-compose or local install)
docker compose -f docker/docker-compose.yml up -d postgres redis

# 3. Run migrations
alembic upgrade head

# 4. Start the API
uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```

OpenAPI docs are served at `/docs` and `/redoc`.

### Dev admin (development only)
When `ENVIRONMENT=development`, the application **idempotently** seeds an admin user from
`ADMIN_EMAIL` + `ADMIN_PASSWORD` (defaults in `.env.example`: `admin@example.com` / `ChangeMe123!`).
The admin is **never** seeded in production.

## News provider abstraction
External providers implement `app/services/news_providers/base.py:NewsProvider`. The default
implementation is NewsAPI.org; **GNews** and **RSS/Atom feeds** are shipped out of the box.
Add Mediastack, NewsData.io, or an enterprise feed by:

1. Subclassing `NewsProvider`.
2. Registering the class in `news_providers/__init__.py:_REGISTRY`.

Set `NEWS_PROVIDER=newsapi|gnews|rss` in `.env` to select the active provider.
RSS reads from `RSS_FEEDS` (comma-separated URLs). If the configured provider is unavailable,
manual ingestion via `POST /ingest-news` continues to work — the application logs the failure
and degrades gracefully (it never crashes).

## Background workers
Long-running batch ingestion runs on **RQ** (Redis-backed queue). Enqueue with
`POST /api/v1/fetch-external-news-async` and poll `GET /api/v1/jobs/{id}`. Start the worker
with `python -m app.workers.worker` (or via `supervisord_worker.conf`).

## Semantic clustering (pgvector)
Every extracted event gets a 384-dim embedding stored in a `pgvector` column. Query the
`k`-nearest events with `GET /api/v1/events/{event_id}/similar?limit=5`. The default embedder
is a fast, deterministic hashing bag-of-words (no ML deps); swap in
`sentence-transformers/all-MiniLM-L6-v2` or `text-embedding-3-small` by editing
`app/services/embeddings.py:embed_text`.

## Slack alerts (opt-in)
Set `SLACK_WEBHOOK_URL` in `.env` and the risk-prediction agent will post structured alerts to
Slack whenever a detected event meets `SLACK_ALERT_MIN_SEVERITY` (default `high`). Slack failures
are logged and never block the pipeline.

## LLM abstraction
`app/services/llm_client.py` wraps the Emergent universal LLM library and exposes a single
`complete_json` interface. Provider/model can be swapped via `LLM_PROVIDER` / `LLM_MODEL` env
vars without touching agent code. Calls are retried with exponential backoff and memoized in
Redis to keep costs predictable.

## Security baseline
* Bcrypt password hashing, JWT (HS256), short-lived tokens.
* Strict Pydantic V2 schemas — unknown fields rejected.
* SlowAPI rate limiting (per user / per IP) with graceful `429` envelope.
* Security headers middleware (HSTS, CSP, X-Frame-Options, …).
* Centralized exception handler — internal errors never leak to clients.
* Secrets live exclusively in `.env`; nothing hardcoded.

## Testing
```bash
pytest -q
```
Tests cover health, auth, validation, dedup, the full agent pipeline (LLM mocked),
and security helpers.

## Migrations
```bash
alembic revision --autogenerate -m "add foo"
alembic upgrade head
```

## License
MIT
