# ADAMN — Feature Matrix (verified state, 2026-12-09)

Status key: **Works** = implemented + tested/live-verified · **Demo** =
works on clearly-labeled synthetic data · **Partial** = works with stated limits.

| Capability | Status | Evidence |
|---|---|---|
| JWT auth + lockout + TOTP 2FA | Works | identity module; TOTP login UI added this pass |
| RBAC (admin/engineer/analyst/operator/viewer/user) | Works | require_role; tool/pipeline gating |
| Admin user management | Works (new) | `/auth/users` CRUD; tests incl. self-deactivate block |
| Workspace isolation | Works (per-user) | documents/collections/sessions/assets/investigations/vision owner-scoped; admin = all. Not yet first-class tenant entity |
| Document ingestion PDF/DOCX/TXT/HTML/CSV/XLSX/images | Works | knowledge parsers + async jobs; live upload→completed verified |
| Hybrid retrieval (dense+sparse RRF) + citations | Works | live search returned cited chunks; citation guard sanitizes ungrounded claims |
| Agent chat (SSE, tools, sessions, artifacts) | Works | LangGraph bounded; live agent run verified, guard flagged unverified claims |
| Incident investigation + report export | Works (new) | persisted investigations, `.md` export, reviewer status |
| Industrial data analysis | Works (new backend) | `/analytics/profile` pandas: stats/missing/anomalies/trend/correlations |
| Asset registry | Works | owner-scoped CRUD |
| Predictive maintenance | Demo/Rule-based | telemetry history + `/risk` thresholds/trends; demo fleet synthetic-labeled; **not** a trained ML model |
| Vision inspection | Works | OCR+VLM endpoint; history persisted (new); live suite covers pipeline (transient VRAM flake when models contend) |
| Model manager | Works | role assignment, installed list, loaded/VRAM, admin load/unload |
| Dashboard/observability | Works (new aggregate) | `/dashboard/summary`: DB counts, Ollama, GPU, CPU/RAM, Docker probe |
| Audit trail | Works | append-only events; admin list + dashboard recent |
| HITL approvals | Works | approvals console + digest |
| Benchmarks/evals | Works | benchmark dashboard + suites under `eval/` |
| Docker code sandbox | Partial | fail-closed config; runtime must be verified per-host (dashboard now probes daemon honestly) |
| Docling/PaddleOCR/Qdrant/garak | Partial (opt-in) | adapters exist, off by default, not live-validated here |

## Deliberately not claimed
Air-gap certification, production readiness for confidential data, ML-validated
predictive maintenance, semantic-entailment proof from the citation guard
(deterministic lexical/numeric checks only).
