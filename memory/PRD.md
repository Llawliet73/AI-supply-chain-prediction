# PRD – AI Supply Chain Disruption Predictor

## Original problem statement
Production-quality backend that ingests supply-chain news, extracts disruption events,
predicts downstream risk, generates mitigation plans, and exposes secure REST APIs.
Stack: FastAPI, SQLAlchemy 2 async, Alembic, PostgreSQL 15 + pgvector, Redis, SlowAPI,
LangGraph, LiteLLM (via emergentintegrations → Claude Sonnet 4.5), Pydantic V2, structlog,
JWT+bcrypt, Pytest, Docker, RQ.

## Personas
Supply-chain analyst · Operations manager · Procurement · Admin/auditor.

## Core requirements (static)
Backend-only. PostgreSQL + pgvector + Alembic. 4 single-responsibility LangGraph agents.
JWT auth with dev-only idempotent admin seed. Pluggable news provider abstraction.
SlowAPI rate limiting, security headers, canonical error envelope. Structured JSON logs
with request-id + agent timings. Redis-backed LLM response cache. Comprehensive tests.

## What's implemented (Feb–Mar 2026)

### Iteration 1
* Full project structure under `backend/app/*`.
* Auth (register/login/JWT/admin seed).
* Endpoints: `/api/v1/health`, `/auth/*`, `/ingest-news`, `/predict-risk`,
  `/fetch-external-news`, `/supply-alerts`.
* 4 agents (LangGraph pipeline).
* LLM client wrapping Emergent (Claude Sonnet 4.5) with retries + caching.
* News provider abstraction + NewsAPI implementation.
* Middleware, exception handler, docker-compose, Alembic.
* 13 pytest tests + 11/11 real E2E verifications.

### Iteration 2
* **GNews** + **RSS** provider implementations (opt-in via env).
* **RQ worker** for async external-news ingestion (`POST /fetch-external-news-async`,
  `GET /jobs/{id}`). Supervisor-managed `rq-worker`.
* **pgvector semantic clustering** — 384-d hashing embedder, `GET /events/{id}/similar`.
* **Alert status transitions** — `PATCH /supply-alerts/{id}` with envelope validation.
* **Opt-in Slack alerts** — configurable min-severity, non-blocking on failure.
* 19 pytest tests + 14/14 real E2E verifications (100% pass).

## Backlog (prioritized)
* P1 – Swap the hashing embedder for `text-embedding-3-small` (via Emergent LLM key).
* P2 – Email delivery (Resend / SendGrid) mirroring the Slack notifier.
* P2 – Historical analytics endpoint (severity/country/industry rollups over time).
* P3 – GraphQL API.

## Test credentials
See `/app/memory/test_credentials.md`.
