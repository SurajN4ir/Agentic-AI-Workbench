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
