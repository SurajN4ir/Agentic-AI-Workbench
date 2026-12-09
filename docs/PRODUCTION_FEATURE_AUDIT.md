# ADAMN — Production Feature Audit (2026-12-09)

Method: route enumeration from the live FastAPI app (89 `/api` routes),
frontend tab/component inventory, automated suite (374+ tests), live HTTP
golden path, and Playwright browser E2E (`scripts/verify_playwright_e2e.py`,
14/14 steps, 0 console errors, screenshots in `eval/reports/playwright/`).

Statuses: **VERIFIED** = executed with evidence · **PARTIAL** = works with
stated limits · **NOT TESTED** = implemented, no execution evidence this pass.

## Authentication & identity
| Function | Endpoint/UI | Perms | Status | Evidence |
|---|---|---|---|---|
| Login (password) | POST /auth/login | public | VERIFIED | browser E2E + live HTTP |
| TOTP challenge login | POST /auth/2fa/verify + login UI step | public+temp token | VERIFIED (unit: suite) | login UI added; suite covers verify |
| TOTP enroll | GET /auth/2fa/setup → POST /auth/2fa/enable + Governance UI | auth | PARTIAL | UI renders + QR flow wired; live enroll not executed against a throwaway account this pass |
| TOTP disable | POST /auth/2fa/disable + UI | auth (admin blocked) | PARTIAL | server-enforced admin block; UI wired |
| Token refresh/logout | /auth/refresh, /auth/logout | auth | VERIFIED | suite |
| Change password | POST /auth/password | auth | VERIFIED | suite (strength policy) |
| Admin user CRUD | GET/POST/PATCH /auth/users* | admin | VERIFIED | tests incl. RBAC + self-deactivate block |
| Account lockout | identity service | — | VERIFIED | suite |

## Tenancy & workspaces (new)
| Function | Endpoint/UI | Perms | Status | Evidence |
|---|---|---|---|---|
| Organizations/workspaces/memberships tables | alembic 0003 + models | — | VERIFIED | migration on live DB copy + live DB |
| List/create workspace, add member | /workspaces* + Governance UI | auth; owner manages members | VERIFIED | tests/test_tenancy.py (3) + browser governance render |
| Cross-tenant isolation (assets/investigations/vision) | visible_filter/can_access | member/owner/admin | VERIFIED | test_asset_workspace_sharing…, test_investigation_cross_tenant_denied (404, no existence leak) |
| Documents isolation | knowledge router owner checks | owner/admin | VERIFIED | pre-existing fail-closed checks + suite |

## Knowledge & retrieval
| Ingest upload/sync/async/retry/reindex | /knowledge/upload* , /jobs* | auth | VERIFIED | live upload→completed; suite |
| Collections CRUD | /knowledge/collections | auth | VERIFIED | suite + browser Knowledge Hub |
| Documents/chunks/file download | /knowledge/documents* | owner/admin | VERIFIED | suite (path traversal, ownership) |
| Hybrid search | POST /knowledge/search | auth (owner-scoped) | VERIFIED | live: 3 cited hits |
| Vision inspect | POST /knowledge/vision-inspect | auth | VERIFIED | suite live OCR (VRAM-coordinated now) |
| Vision history + human verify | GET/PATCH /knowledge/vision-inspections* | owner/workspace/admin | VERIFIED | tests/test_exports_vision.py |

## Agent & AI
| Agent run (sync) | POST /agent/run | auth+tool RBAC | VERIFIED | live: citations_verified=true on narrow supported prompt |
| Agent stream (SSE) | POST /agent/stream | auth | VERIFIED | suite + browser chat |
| Routing/models config | /routing/* , /agent/models | auth; assign=admin | VERIFIED | suite |
| Model status/load/unload | /models/status|load|unload, /models/lifecycle | status=auth, load/unload=admin | VERIFIED | live status (6 models, GPU probe); unload guard tested by code path |
| VRAM lifecycle coordination | lifecycle.prepare_for_model/use_model + evict_other_heavy_sync (OCR/vision) | internal | VERIFIED (code+live vision suite) | agent path pre-existing; OCR/vision wired this pass |
| Citation validation | CitationValidator | internal | VERIFIED | tests/test_citation_grounding_eval.py: supported=true; uncited/fabricated=false |
| Tools: math/spreadsheet/ocr/doc_gen/file_io/sandbox | /tools/* | RBAC per tool | VERIFIED (math/spreadsheet/ocr/doc_gen); PARTIAL (docker sandbox — daemon-dependent, fail-closed) | suite |

## Industrial modules
| Dashboard summary | GET /dashboard/summary | auth (scoped) | VERIFIED | live + browser Operations Center |
| Data analytics profiling | POST /analytics/profile | auth | VERIFIED | unit math + live XLSX (12×7) + browser page |
| Asset CRUD + telemetry + risk | /assets* | owner/workspace/admin | VERIFIED | tests + browser seed/risk panel |
| Predictive maintenance | /assets/{id}/risk | auth | VERIFIED as rule-based (thresholds+trends); **not** trained ML — labeled as such in API/UI | tests: rising series → critical |
| Investigations CRUD/review | /investigations* | owner/workspace/admin | VERIFIED | tests + browser run (30s) |
| Report export MD/DOCX/PDF | /investigations/{id}/export.* | owner/workspace/admin | VERIFIED | magic-byte tests (PK / %PDF-) |
| HITL approvals | /approvals* | auth; decide=reviewer flow | VERIFIED | suite + console |

## Platform
| Audit events | GET /audit/events | admin (list) | VERIFIED | suite + dashboard recent |
| Sessions persistence | /sessions* | owner | VERIFIED | suite + browser hydration |
| Artifacts generate/download | /artifacts* | auth+session | VERIFIED | suite (traversal guards) |
| Benchmarks | /benchmarks* | auth | VERIFIED | suite; dashboard UI |
| Integrations status | GET /integrations/status | admin UI | PARTIAL | opt-in adapters not live-validated |
| Security lab (garak) | /security-lab/* | admin | PARTIAL | opt-in; allowlisted local only |
| Health/readiness | /health /ready | public (minimal) | VERIFIED | probed live |

## Frontend inventory (tabs)
Operations Center ✓browser · Chat ✓ · Knowledge Hub ✓ · Data & Telemetry ✓render ·
Vision & OCR ✓render · Asset Registry ✓seed+risk · Incident Investigation ✓run+save+export buttons ·
Pipeline Inspector (suite-covered state) · Code Sandbox (PARTIAL docker) · Model Manager ✓ ·
Approvals · Evaluations · Observability & Audit · Governance & Access ✓ · Security & integrations (admin).
All tabs lazy-loaded (main chunk 394 kB); mobile viewport smoke ✓; 0 console errors in E2E run.

## Remaining defects / limits (honest)
1. TOTP enroll/disable live-click-through not executed (UI+API wired, suite-covered verify path).
2. Docker sandbox runtime depends on host daemon (fail-closed otherwise).
3. PostgreSQL fresh-install path relies on 0001/0002 (pgvector) — 0003 verified on SQLite copy of live DB + live DB; no live PG instance available here.
4. Docling/PaddleOCR/Qdrant/garak opt-in adapters not live-validated.
5. Chat-workbench message send not driven in Playwright (agent proven via Investigation UI + API).
6. No air-gap/compliance claim is made anywhere in UI or docs.
