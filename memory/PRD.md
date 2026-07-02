# PRD – AI Supply Chain Disruption Predictor

## Backend (COMPLETE, all endpoints tested E2E)
Iteration 1 + 2 delivered: 4-agent LangGraph pipeline, NewsAPI/GNews/RSS providers,
RQ worker, pgvector clustering, alert-status transitions, Slack alerts, JWT auth,
19/19 pytest + 14/14 E2E tests passing.

## Phase 1 Frontend (SCOPED, not yet built — needs a fresh session)
User confirmed CRA+JS+Tailwind+shadcn stack + Recharts.

### Backend endpoints to ADD before frontend build
1. `GET /api/v1/analytics/summary` — total_articles, today_articles, events_detected,
   active_alerts, critical_alerts, avg_risk_score, mitigation_count, success_rate,
   avg_agent_runtime_ms, system_health{db,redis}
2. `GET /api/v1/analytics/timeseries?days=30` — alerts_over_time[], severity_breakdown{},
   top_countries[], top_industries[], risk_trend[]
3. `GET /api/v1/agents/stats` — per-agent: last_execution, avg_runtime_ms, success_rate,
   failure_count, retries (drives Agent Monitor page)
4. `notification_settings` table (user_id FK, slack_enabled, email_enabled, email_address,
   updated_at) + `GET`/`PUT /api/v1/settings/notifications`
5. Refactor `services/slack_notifier.py` into `services/notifications/` with
   `NotificationProvider` base + `SlackProvider` + `EmailProvider` interface (Resend
   adapter stubbed, disabled unless EMAIL_PROVIDER env set)

### Frontend pages (Phase 1)
1. Login + Signup (JWT, remember-me, protected routes)
2. Executive Dashboard (KPI cards + Recharts: alerts-over-time line, severity pie,
   top-countries bar + system-health card + recent-alerts table)
3. News Ingestion (manual form + async external-news trigger + job status poll)
4. Events Explorer (filterable table + drawer with pgvector similar-events)
5. Alerts Center (filters + PATCH status transitions + severity color coding)
6. AI Agent Monitor (per-agent status cards + execution history charts + queue depth)
7. Notification Settings (Slack Connected/Not-Configured card, Email provider status,
   per-user preferences UI)

### Deferred to Phase 2
Admin panel, command palette (Ctrl+K), dark mode toggle, advanced analytics,
workflow history, API usage, notification drawer, Framer Motion polish,
Vite+TS+TanStack Query migration.

## Test credentials
`admin@example.com` / `ChangeMe123!` — see `/app/memory/test_credentials.md`.
