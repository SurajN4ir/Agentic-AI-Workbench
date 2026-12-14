# ADAMN — Progress Log

## 2026-12-09 — Master build pass (branch `feat/adamn-master-build`)
- Stage 0: reference site inspected (18 modules; metrics fabricated there —
  not reproduced). Repo baseline: 322 passed/1 live-vision fail (transient
  VRAM)/1 skipped; frontend build clean.
- New backend modules: `app/dashboard` (real aggregate summary),
  `app/analytics` (pandas profiling), `app/investigations` (persisted
  investigations + `.md` export), `app/models/router` (status/load/unload),
  `app/identity/admin_router` (admin user CRUD).
- Assets: owner-scoping fixed (was returning all users' assets),
  `asset_telemetry` history, `/risk` predictive indicators, `/seed-demo`
  synthetic fleet (labeled, idempotent).
- Vision: inspections persisted + owner-scoped history endpoint.
- Frontend: TOTP login step (was a dead end), Governance & Access tab,
  dashboard live CPU/RAM/GPU/Docker status (removed hardcoded OK badges),
  backend analytics panel in Telemetry, seed+risk in Asset Registry,
  investigation save/export/history, vision history, model loaded/VRAM +
  unload, ADAMN branding.
- Verified: 374 passed/1 skipped; ruff clean; frontend build clean; live
  golden path over HTTP incl. real agent run with citation-guard sanitization.
  Demo test data cleaned up afterwards.

## Next actions (resume here)
1. Alembic migration for `asset_telemetry`, `investigations`, `vision_inspections`.
2. Apply lifecycle eviction in OCR/vision path (VRAM contention).
3. Asset-code unique-per-owner; first-class workspace entity.
4. Vision human-verification UI; investigation DOCX export.
5. TOTP enroll/disable UI; frontend code-splitting.


## 2026-12-09 (later) — Production-grade completion pass
- Alembic 0003 (tenancy tables, telemetry/investigations/vision tables,
  workspace_id columns, per-owner asset_code uniqueness): verified on a copy
  of the live DB (data preserved: 2 users/12 docs), downgrade+upgrade
  round-trip, same-code-two-owners insert test; applied to live DB.
  Fixed pre-existing broken alembic.ini/env.py along the way.
- Tenancy: organizations/workspaces/memberships, server-side visibility
  (owner OR workspace member; admin all; 404-not-403 on single reads),
  cross-tenant tests (tests/test_tenancy.py).
- VRAM: sync eviction in OCR vision engine + prepare_for_model in
  vision-inspect endpoint (agent path already coordinated).
- Exports: investigation DOCX/PDF via existing stdlib generators (magic-byte
  tests); vision human-verification endpoint + UI toggle.
- TOTP enroll/disable UI + workspace management in Governance; login label
  a11y; lazy-loaded tabs (main chunk 516->394 kB).
- Citation grounding eval: supported=true / uncited=false / fabricated=false
  (tests/test_citation_grounding_eval.py); LIVE agent run achieved
  citations_verified=true on turbine manual with a strict-format prompt.
- Playwright browser E2E: 14/14 steps, 0 console errors, screenshots in
  eval/reports/playwright/ (scripts/verify_playwright_e2e.py).
- Full suite: 383 passed, 1 skipped. Ruff clean.
- Live bug found & fixed: existing DBs lacked workspace_id columns
  (migration applied live + init_db safety patch).
