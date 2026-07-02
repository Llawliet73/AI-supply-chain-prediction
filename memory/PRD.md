# PRD – AI Supply Chain Disruption Predictor

## Original problem statement
Production-quality backend that ingests supply-chain news, extracts disruption events,
predicts risk, generates mitigation plans, and exposes secure REST APIs.
Stack: FastAPI, SQLAlchemy 2 async, Alembic, PostgreSQL + pgvector, Redis, SlowAPI,
LangGraph, LiteLLM (via `emergentintegrations`), Pydantic V2, structlog, JWT + bcrypt,
Pytest, Docker.

## Personas
* Supply-chain analyst
* Operations manager
* Procurement team
* Admin / auditor

## Core requirements (static)
* Backend only (no dashboard).
* PostgreSQL + pgvector, migrations via Alembic.
* 4 single-responsibility agents orchestrated with LangGraph.
* JWT auth, bcrypt hashes, dev-only idempotent admin seed via ENV.
* News provider abstraction (NewsAPI first; RSS / GNews / Mediastack pluggable).
* Rate limiting (SlowAPI), security headers, centralized error envelope.
* Structured JSON logging with request id + agent timings.
* Redis-backed LLM response cache.
* Full test suite (unit, integration, edge cases, mocked LLM).

## Architecture (implemented)
```
FastAPI (v1) → LangGraph orchestrator
                ├── Ingestion (validate + normalize + dedupe + persist)
                ├── Event Extraction  (LLM → structured events)
                ├── Risk Prediction   (LLM → probability + reasoning + alerts)
                └── Mitigation Planner (LLM → strategies + recovery ETA)
                        ↓
                    PostgreSQL + Redis
```

## What's implemented (Feb 2026)
* Full project structure under `backend/app/*`.
* Auth (register / login / JWT / admin seed).
* Endpoints: `/api/v1/health`, `/auth/*`, `/ingest-news`, `/predict-risk`,
  `/fetch-external-news`, `/supply-alerts`.
* Agents 1-4 + LangGraph pipeline (`app/orchestration/graph.py`).
* LLM client wrapping Emergent universal LLM (Claude Sonnet 4.5) with retries + caching.
* News provider abstraction + NewsAPI implementation.
* Middleware: request-id, security headers, SlowAPI, centralized exception handler.
* Alembic + docker-compose (postgres+redis+api).
* 13 pytest tests (auth, validation, pipeline dedup, security helpers) — all passing.

## Backlog (prioritized)
* P1 – Add GNews / RSS provider implementations.
* P1 – Background worker (RQ or Celery) for asynchronous batch ingestion.
* P2 – pgvector semantic clustering of similar events.
* P2 – Alert status transitions endpoint (`PATCH /alerts/{id}`).
* P2 – Email / Slack alert delivery.
* P3 – GraphQL API.

## Test credentials
See `/app/memory/test_credentials.md`.
