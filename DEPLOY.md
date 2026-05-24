# Deployment Runbook

End-to-end deploy of the Analytics Platform:

- **Backend** (FastAPI + Celery + Postgres + Redis) → **Render** via `render.yaml`
- **Frontend** (Next.js) → **Vercel**

You'll need accounts on [github.com](https://github.com), [render.com](https://render.com), and [vercel.com](https://vercel.com).

---

## 1. Push the two repos to GitHub

You should already have two empty repos created:

- `https://github.com/Rahulborude1/analytics-backend`
- `https://github.com/Rahulborude1/analytics-frontend`

From this folder (the parent of both repos):

```bash
# backend
cd analytics-backend
git remote add origin https://github.com/Rahulborude1/analytics-backend.git
git branch -M main
git push -u origin main

# frontend
cd ../analytics-frontend
git remote add origin https://github.com/Rahulborude1/analytics-frontend.git
git branch -M main
git push -u origin main
```

(`git init` and the initial commits have already been done for you — those `push` commands ship them.)

---

## 2. Backend on Render (one-click Blueprint)

1. Sign in to [render.com](https://render.com).
2. Top-right **New** → **Blueprint**.
3. Connect your GitHub account if you haven't, and pick the **`analytics-backend`** repo.
4. Render reads [`render.yaml`](./render.yaml) and shows a plan: 1 Postgres + 1 Redis + 1 Web service (`analytics-api`) + 1 Worker (`analytics-worker`). Click **Apply**.
5. First build takes ~5–10 min (it builds the Dockerfile twice — once for API, once for worker). Watch the logs in the Render dashboard.
6. The web service runs `alembic upgrade head` automatically before going live (configured via `preDeployCommand` in `render.yaml`).
7. When the build is green, click **`analytics-api`** in the dashboard and copy its URL (something like `https://analytics-api.onrender.com`). Verify:
   ```bash
   curl https://analytics-api.onrender.com/api/v1/health
   # -> {"status":"ok"}
   curl https://analytics-api.onrender.com/api/v1/health/ready
   # -> {"status":"ready","database":"ok","redis":"ok"}
   ```

> **Free-plan note:** Render's free web services sleep after 15 min idle and the free Postgres expires after 90 days. Fine for an assessment demo; upgrade if you need it always-on.

### Optional: seed the demo data on the live backend

In the Render dashboard, open the `analytics-api` service → **Shell** tab → run:

```bash
python scripts/seed.py
```

That creates the demo organization, four users (one per role), an API key, three sources, 3,000 demo events, four saved queries, and a populated dashboard. The script is idempotent.

---

## 3. Frontend on Vercel

1. Sign in to [vercel.com](https://vercel.com).
2. **Add New…** → **Project** → import the **`analytics-frontend`** repo from GitHub.
3. Vercel auto-detects Next.js. The defaults are fine.
4. Expand **Environment Variables** and add **one**:

   | Name | Value |
   |------|-------|
   | `NEXT_PUBLIC_API_URL` | `https://analytics-api.onrender.com/api/v1` (your Render backend URL + `/api/v1`) |

5. **Deploy**. First build takes ~2 min.
6. Copy the Vercel URL when it's done (e.g. `https://analytics-frontend.vercel.app`).

---

## 4. Wire the frontend URL into the backend's CORS

The browser needs the backend to explicitly allow the Vercel origin (and the cross-site cookie to be accepted):

1. Render dashboard → **`analytics-api`** → **Environment** tab.
2. Find `CORS_ORIGINS` (currently empty — the Blueprint marks it `sync: false` so it's safe to set per environment).
3. Set the value to the Vercel URL **without** a trailing slash:
   ```
   https://analytics-frontend.vercel.app
   ```
   (Comma-separate if you have multiple, e.g. preview deployments.)
4. **Save Changes** — Render auto-redeploys the API. ~1 min.

The cookie code already switches to `SameSite=None; Secure` when `ENVIRONMENT=production`, which is what the cross-site Vercel↔Render flow needs.

---

## 5. End-to-end smoke test

Open the Vercel URL in a fresh browser tab:

1. You should be redirected to `/login`.
2. Sign up a new account, **or** (if you ran `scripts/seed.py` in step 2's optional bit) sign in with `owner@demo.analytics` / `demo-password-123`.
3. Land on `/dashboards`, click the seeded dashboard, watch widgets render with real data.
4. Try sharing it publicly — the public `/share/{token}` URL works without auth.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Login succeeds but every subsequent request returns 401 | `CORS_ORIGINS` missing the Vercel URL, or you set it with a trailing `/` | Edit on Render, redeploy |
| Login fails with a CORS console error | Same as above, or the Vercel preview URL differs from the production URL | Add both URLs (comma-separated) to `CORS_ORIGINS` |
| Render API service shows "Application Error" on first start | Migration failed | Open the service log; usually a `DATABASE_URL` typo — the Blueprint sets it via `fromDatabase` so this is rare |
| The frontend can't reach the backend at all | `NEXT_PUBLIC_API_URL` is wrong, or missing the `/api/v1` suffix | Edit in Vercel → Environment Variables → redeploy |
| First request after 15 min is slow | Render free-tier cold start | Upgrade to Starter, or accept it for the demo |

---

## What gets deployed

```
Render account
├── analytics-db      (managed PostgreSQL, free plan)
├── analytics-redis   (managed Redis, free plan)
├── analytics-api     (FastAPI + uvicorn, Docker, free plan)
└── analytics-worker  (Celery worker, Docker, free plan)

Vercel account
└── analytics-frontend (Next.js, Hobby plan)
```
