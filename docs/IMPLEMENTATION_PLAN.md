# ADAMN — Implementation Plan & Backlog

Branch: `feat/adamn-master-build` (from `main` @ 5ab806f). Checkpoint branch
created before changes; no existing data destroyed (verified: 12 pre-existing
documents intact after live verification).

## Stage 0 — Assessment (done)
- Reference app inspected; repo mapped (FastAPI + React, SQLite default,
  Ollama local, LangGraph bounded agent, hybrid RAG, JWT/TOTP/RBAC).
- Baseline: 322 passed / 1 failed / 1 skipped (live vision test, transient
  VRAM contention — passes standalone). Frontend `tsc`+`vite build` clean.

## Stage 1–2 — Golden path (done)
Login (+TOTP step UI) → workspace-scoped Knowledge Hub → async upload →
ingestion/indexing → hybrid search → agent investigation → persisted
investigation report (`.md` export) → audit trail. Verified live over HTTP
(login, dashboard, upload-async→completed, search=3 hits, analytics,
seed+risk, investigation create/export, agent run with citation guard).

## Stage 3 — Industrial modules (done this pass)
1. **Dashboard** `/dashboard/summary` — real DB counts (owner-scoped; admin
   all), Ollama installed/loaded, GPU (nvidia-smi probe), CPU/RAM (psutil),
   Docker daemon probe. Removed hardcoded "ENGINE ISOLATED/BOUNDED" badges.
2. **Data analysis** `/analytics/profile` — pandas profiling: missing %,
   stats, IQR + |z|>3 anomalies, least-squares trend, correlations; CSV+XLSX.
3. **Assets + predictive maintenance** — owner-scoped CRUD (was unscoped),
   `asset_telemetry` history, `/risk` (rule thresholds + trends + human-review
   recommendations), idempotent `/seed-demo` synthetic fleet (labeled).
4. **Investigations** — persisted model + CRUD + reviewer status + `.md` export.
5. **Vision history** — `vision_inspections` persisted per run, owner-scoped list.
6. **Model manager** — `/models/status` (installed+loaded+GPU+budgets),
   admin `/models/load|unload` (refuses while inference active).
7. **Governance/users** — `/auth/users` admin CRUD (create, enable/disable),
   sovereignty posture from live config.

## Stage 4–5 — Integration & quality (done)
- 8 new tests (`tests/test_adamn_modules.py`): profiling math, auth gates,
  telemetry→risk, seed idempotency/labeling, investigation CRUD/export/review,
  dashboard shape, admin RBAC, models auth.
- Full suite: **374 passed, 1 skipped**. Ruff clean. Frontend build clean.

## Remaining backlog (prioritized, not done)
1. Alembic migration for new tables (currently auto-created on SQLite via
   `init_db`; Postgres production needs explicit migration).
2. Asset `asset_code` unique-per-owner (DB constraint is currently global).
3. Workspace/tenant as first-class entity (today: per-user scoping +
   collections; admin sees all).
4. Real sensor connectors; vision verification workflow (`verified_by_human`
   flag exists, UI pending); investigation DOCX export via artifacts.
5. Frontend code-splitting (bundle >500 kB warning); TOTP enroll/disable UI.
6. Docker sandbox runtime re-verification on target host.
