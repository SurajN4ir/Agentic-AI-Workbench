# ADAMN — Test Report (2026-12-09)

## Automated suite
- Baseline (before this pass): 322 passed, 1 failed, 1 skipped.
  Failure: `test_real_image_ingestion_and_search` — Ollama HTTP 500 under
  VRAM contention; passes standalone (re-verified). Root cause: multiple
  heavy models resident on 8 GB GPU. Mitigation exists in agent path
  (lifecycle eviction); OCR path does not yet evict — tracked.
- After this pass: **374 passed, 1 skipped** (133s). Skip =
  Windows symlink test (pre-existing).
- New tests: `tests/test_adamn_modules.py` (8 tests): dataset profiling
  math (missing/trend/correlation), analytics auth gate, asset
  telemetry→critical risk, seed-demo idempotency + `synthetic_demo` labels,
  investigation create/export/review, dashboard shape + honesty note,
  admin users RBAC + self-deactivate block, models-status auth gate.
- Lint: `ruff check app/ tests/test_adamn_modules.py` — all checks passed.
- Frontend: `tsc -b && vite build` clean (1949 modules); `oxlint` clean.
  One TS error found & fixed during build (await in state updater).

## Live verification (local stack, this machine)
Backend (uvicorn :8000) + Ollama (:11434, 6 models) + rebuilt SPA:
- Login (demo admin created for the test, removed afterwards): 200
- `GET /dashboard/summary`: 200 — 6 Ollama models, GPU source `nvidia-smi`,
  CPU/RAM via psutil (machine under load: RAM 92.8%)
- Upload `turbine_maintenance_spec_v4.docx` (async) → `completed`; search
  returned 3 cited hits
- Analytics on `production_defect_metrics_q3.xlsx`: 200, 12 rows × 7 cols
- Seed demo fleet: 3 assets created; COMPRESSOR-003 risk = `critical`
  (98.2 °C / 11.5 mm/s rules) with 48 synthetic readings
- Agent run (llama3.2, 2 tool calls): 200; citation guard sanitized
  ungrounded claims and reported `citations_verified=false` honestly;
  investigation persisted + `.md` export downloaded (HTTP 200)
- Cleanup: demo user + all its documents/assets/investigations/audit rows
  deleted; pre-existing 12 documents and 2 users intact.

## Hardware/perf observations
RTX 5050 8 GB: qwen3.5:4b vision + llama3.2 + gemma4:e4b co-residency causes
vision HTTP 500s. Single-heavy-model lifecycle policy should be applied to
the OCR/vision path too (backlog). Full pytest (incl. live Ollama tests)
≈133 s.


## Addendum — production-grade pass (same day)
- New suites: tests/test_tenancy.py (3), tests/test_exports_vision.py (2),
  tests/test_citation_grounding_eval.py (4). Full run: **383 passed, 1 skipped**.
- Alembic 0003 verified on live-DB copy: upgrade+downgrade+upgrade;
  data preserved; per-owner asset uniqueness enforced by DB.
- Live agent: citations_verified=true (llama3.2, turbine manual, strict prompt).
- Playwright E2E (scripts/verify_playwright_e2e.py): 14/14 PASS, 0 console
  errors; screenshots eval/reports/playwright/01..08.
- Frontend build: main chunk 394 kB (lazy tabs), was 516 kB.
