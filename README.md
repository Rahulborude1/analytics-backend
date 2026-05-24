# Analytics Platform — Backend

A production-grade backend for a **Real-Time Analytics & Reporting Platform** — a
lightweight Mixpanel/Metabase-style tool. Organizations ingest events from
multiple sources, then explore them through saved queries, dashboards, and
shareable widgets.

Built with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.0 (async)**, **Celery**,
and **Redis**.

---

## Features

| Module | What it does |
|--------|--------------|
| **Auth & Multi-Tenancy** | Email/password signup, JWT access tokens + rotating refresh-token cookies, role hierarchy (Owner → Admin → Analyst → Viewer), invite-based onboarding, organization-level data isolation |
| **Data Ingestion** | Event API (single + batch), CSV upload, webhook receivers, API-key management (generate/revoke/rotate), async processing via Celery, per-key rate limiting, month-partitioned time-series storage |
| **Dashboards & Query Engine** | Structured query specs compiled to safe parameterized SQL (count/unique/sum/avg, filters, breakdowns, time bucketing), Redis result caching, dashboards with chart widgets, public read-only sharing |

## Architecture

Clean, layered separation — each layer depends only on the one below it:

```
Router      HTTP concerns: parse, validate, shape responses
   │
Service     Business logic, transactions, orchestration
   │
Repository  Data access — all SQLAlchemy lives here; OrgScopedRepository
   │        enforces tenant isolation in one place
Model       SQLAlchemy ORM
```

* **Async throughout** — async FastAPI endpoints and async SQLAlchemy for the
  API; the Celery worker uses a separate synchronous engine.
* **Tenant isolation** — every tenant-scoped query is funnelled through
  `OrgScopedRepository`, which injects `WHERE organization_id = …`.
* **Centralized errors** — an `AppException` hierarchy plus app-level handlers
  produce one consistent JSON error envelope; routers never shape errors.
* **Observability** — structured logging (structlog), correlation IDs on every
  request, `/health` + `/health/ready` probes, Prometheus metrics at `/metrics`.

```
app/
├── api/           routers (api/v1/) + shared dependencies
├── core/          config, database, security, logging, exceptions, redis
├── models/        SQLAlchemy models
├── schemas/       Pydantic request/response models
├── repositories/  data-access layer
├── services/      business logic
├── tasks/         Celery app + ingestion / CSV / partition tasks
└── middleware/    correlation IDs, rate limiting
alembic/           database migrations
tests/             pytest suite
scripts/seed.py    demo-data seeder
```

## Quick start

Requires **Docker Desktop**.

```bash
cp .env.example .env
docker compose up -d --build          # postgres, redis, api, worker
docker compose exec api alembic upgrade head
docker compose exec api python scripts/seed.py   # optional: demo data
```

The API is then at **http://localhost:8000** — interactive docs at
**http://localhost:8000/docs**.

The seeder prints demo credentials (e.g. `owner@demo.analytics` /
`demo-password-123`) and an API key.

## Environment variables

All configuration is environment-driven; see [.env.example](.env.example).

| Variable | Purpose |
|----------|---------|
| `ENVIRONMENT` | `development` / `staging` / `production` |
| `DATABASE_URL` | Async PostgreSQL URL (`postgresql+asyncpg://…`) |
| `REDIS_URL` | Redis URL — caching, rate limiting, readiness probe |
| `JWT_SECRET_KEY` | Secret for signing access tokens (set a strong value) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` / `REFRESH_TOKEN_EXPIRE_DAYS` | Token lifetimes |
| `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` | Celery on Redis |
| `CORS_ORIGINS` | Comma-separated allowed origins (the frontend) |
| `RATE_LIMIT_INGEST_PER_MINUTE` | Per-API-key ingestion limit |

## API overview

All routes are under `/api/v1`. Authenticated routes use a bearer access token;
ingestion routes use an `X-API-Key` header.

| Area | Endpoints |
|------|-----------|
| Auth | `POST /auth/{signup,login,refresh,logout}`, `GET /auth/me` |
| Organizations | `GET`/`PATCH /organizations/current` |
| Members | `GET /members`, `PATCH /members/{id}/role`, `DELETE /members/{id}` |
| Invitations | `POST`/`GET /invites`, `DELETE /invites/{id}`, `POST /invites/accept` |
| API keys | `POST`/`GET /api-keys`, `DELETE /api-keys/{id}`, `POST /api-keys/{id}/rotate` |
| Sources | CRUD `/sources` |
| Ingestion | `POST /events`, `POST /events/batch`, `POST /events/import` (CSV), `POST /webhooks/{token}`, `GET /events` |
| Queries | CRUD `/queries`, `POST /queries/run` (ad-hoc), `POST /queries/{id}/run` |
| Dashboards | CRUD `/dashboards`, `PATCH /dashboards/{id}/share` |
| Widgets | CRUD `/widgets`, `GET /widgets/{id}/data` |
| Public | `GET /public/dashboards/{token}` (read-only, no auth) |

## Running migrations

```bash
docker compose exec api alembic upgrade head      # apply
docker compose exec api alembic downgrade -1      # roll back one
```

## Tests

The suite runs against a dedicated `analytics_test` database (created
automatically) and rebuilds the schema per test for isolation. Celery runs
eagerly so ingestion is exercised end-to-end.

```bash
docker compose exec api pytest -q
```

## Deployment (Render)

A [`render.yaml`](./render.yaml) Blueprint defines all four resources — web,
worker, managed PostgreSQL and Redis — so deployment is a single one-click.

1. Push this repo to GitHub.
2. On [render.com](https://render.com) → **Blueprints** → **New Blueprint
   Instance** → connect this repo → **Apply**.
   Render reads `render.yaml`, provisions Postgres + Redis, builds the
   Dockerfile twice (for the `analytics-api` web service and the
   `analytics-worker` background worker), and runs `alembic upgrade head`
   automatically before traffic switches over (configured via
   `preDeployCommand`).
3. After the first build succeeds, copy the `analytics-api` URL — that's the
   base of your API.
4. Once you've deployed the frontend, set the **`CORS_ORIGINS`** env var on
   the `analytics-api` service to the Vercel URL (e.g.
   `https://analytics-frontend.vercel.app`) and trigger a redeploy.

The `JWT_SECRET_KEY` is auto-generated by Render and shared between the
web and worker services. `DATABASE_URL` arrives as a plain `postgres://`;
the app rewrites it to use the `asyncpg` driver automatically.

### Other platforms

The same Docker image works on Railway, Fly.io, or any container host —
just provide PostgreSQL + Redis, set the env vars listed above, and run
`alembic upgrade head` once. See [`DEPLOY.md`](./DEPLOY.md) at the repo
root for the full step-by-step runbook (including the Vercel side).
