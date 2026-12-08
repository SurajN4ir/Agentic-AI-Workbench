# Sovereign Agentic AI Workbench — Product & Architecture Audit

> **Audit Scope & Honesty Notice:** This is a read-only architectural audit of the repository at its current state. No source files, tests, configuration, or prior reports were modified. Every claim below cites verified file paths and code locations; any runtime behavior not executed during this audit is explicitly labeled **not verified**.

---

## 1. Repository Inventory

### 1.1 Backend Architecture (`app/`)
The backend is a modular FastAPI monolith (`app/main.py:81-190`) using SQLAlchemy 2.0 async ORM (`app/database.py`), Pydantic v2 settings (`app/config.py`), LangGraph (`app/agent/graph.py`), and local Ollama HTTP inference (`app/models/ollama.py`).

| Module | Key Files | Responsibility | Status |
| :--- | :--- | :--- | :--- |
| **Core / App Shell** | `app/main.py`, `app/config.py`, `app/database.py` | FastAPI factory, lifespan DB init, CORS, security headers, `/health`, `/ready`, SPA static mount | **Implemented** (note: `add_audit_middleware` claimed in `app/main.py:9` is absent) |
| **Identity & Auth** | `app/identity/{models,schemas,service,dependencies,router}.py` | Bcrypt (12 rounds) + legacy PBKDF2, HS256 JWT access/refresh, TOTP 2FA, account lockout, RBAC (`admin`, `developer`, `analyst`, `user`) | **Implemented** |
| **Audit Service** | `app/audit/{models,schemas,service}.py` | Append-only `AuditEvent` ORM table & `emit_event()` helper | **Implemented** (router-explicit only, no global HTTP middleware) |
| **Model Provider** | `app/models/{base,ollama,registry,schemas}.py` | `OllamaProvider` (loopback-validated `httpx` client), `<think>` tag extraction, role-to-model mapping | **Implemented** |
| **Task Routing** | `app/routing/{service,classifier,keyword_check,metadata_check,schemas,router}.py` | Multi-stage waterfall router: manual override → extension/format → vision/OCR/tabular/PDF → regex keywords → in-memory TF-IDF + LogisticRegression | **Implemented** |
| **Agent Orchestrator** | `app/agent/{graph,service,state,parser,prompts,citation_validator,router}.py` | Bounded LangGraph ReAct loop (`route -> reason -> tool -> synthesize`), SSE streaming, JSON tool-call fallback, unit-aware `CitationValidator` | **Implemented** (`checkpointer` parameter exists in `graph.py:49` but is not wired in `service.py`) |
| **Knowledge & RAG** | `app/knowledge/{models,service,router,chunking,qdrant_index}.py` | Upload, SHA-256 dedup, chunking, batch embeddings, in-Python cosine + BM25 + RRF search, optional Qdrant mirror | **Implemented** (PostgreSQL `Vector(768)` vs default `all-minilm:l6-v2` 384-dim mismatch; search scans all rows in Python) |
| **Parsers & OCR** | `app/knowledge/parsers/*.py`, `app/knowledge/ocr/*.py` | `pdf_parser` (`pypdfium2`), `docx_parser`, `spreadsheet_parser`, `text_parser`, `image_parser`, optional `docling_parser`; `tesseract`, `vision`, optional `paddleocr` | **Implemented** (optional `docling`/`paddleocr` require external packages/models; not live-verified here) |
| **Tools & Sandbox** | `app/tools/{registry,router,interface,math_eval,spreadsheet,file_io,doc_gen_validation}.py`, `app/sandbox/docker_sandbox.py` | RBAC-gated `ToolRegistry`, SymPy AST `math_eval`, `spreadsheet`, `file_io`, fail-closed `DockerSandbox` (`network_mode="none"`, `cap_drop=["ALL"]`, `512m`) | **Implemented** |
| **Deliverables** | `app/artifacts/{models,service,generator,router}.py` | Generates `.docx`, `.xlsx`, `.pptx`, `.pdf` in session workspace; OOXML/DDE/traversal validation | **Implemented** |
| **Benchmarks** | `app/benchmarks/{models,schemas,service,router}.py` | Async benchmark runner (`MockBenchmarkProvider` or live), DB persistence + in-memory `_active_runs` progress | **Implemented** (uses `MockBenchmarkProvider` when `mock=true`) |
| **Integrations** | `app/integrations/{runtime,router}.py` | Runtime inspection for optional Docling, PaddleOCR, Qdrant, Garak | **Implemented** (status reporting) |
| **Security Lab** | `app/security_lab/router.py` | Admin-only bounded `garak` scan launcher targeting local Ollama with isolated env | **Implemented** (requires `garak` venv; not live-verified here) |
| **Network Guard** | `app/network/offline_guard.py` | Legacy `urllib`-only opener blocker (`install_offline_guard()`) | **Dead / Unused** (never called at startup; `app/main.py:68-72` warns `STRICT_OFFLINE` does not enforce egress) |

### 1.2 Frontend Architecture (`frontend/src/`)
React 19/18 + TypeScript + Tailwind v4 SPA (`frontend/vite.config.ts` proxies `/api`, `/health`, `/ready` to `127.0.0.1:8000`).

| Component / File | Responsibility | Status |
| :--- | :--- | :--- |
| `frontend/src/App.tsx` | Auth gate, header health/Ollama monitors, sidebar navigation, Chat workspace (SSE streaming, citation badges, deliverable modal), Code Sandbox & SymPy UI | **Implemented** (chat conversations exist in React `useState` only; lost on reload) |
| `frontend/src/components/OperationsOverview.tsx` | Executive overview, 5-node status strip, live doc/benchmark KPIs, 1-click demo workflows, model fleet card | **Partially Dynamic** (`LOCAL_MODELS` list at lines 29-56 is hardcoded rather than queried from Ollama `/api/tags`) |
| `frontend/src/components/KnowledgeHub.tsx` | Collection manager, file upload, semantic search, chunk inspector | **Implemented** |
| `frontend/src/components/CitationInspectorDrawer.tsx` | Side drawer inspecting cited source chunk, page, and verification status | **Implemented** |
| `frontend/src/components/BenchmarkDashboard.tsx` | Benchmark scenario runner, score charts, run history | **Implemented** |
| `frontend/src/components/IntegrationConsole.tsx` | Admin view for optional integrations and Security Lab (`garak`) scans | **Implemented** |
| `frontend/src/api/client.ts` | Fetch wrapper with JWT bearer storage (`localStorage`), SSE parser | **Implemented** (note: `App.tsx` uses direct `fetch()` for `/api/v1/tools/sandbox` and `/api/v1/tools/math` instead of `ApiClient` methods) |

### 1.3 Dead Code, Mismatches & Duplication
- **Unused `app/network/offline_guard.py`:** `install_offline_guard()` is never invoked anywhere in `app/`.
- **Docstring vs. Code Drift (`app/main.py:9`):** Claims `"Audit middleware (logs every request)"`, which does not exist in `create_app()`.
- **Unused Checkpointer Hook (`app/agent/graph.py:49`):** `AgentGraphBuilder` accepts `checkpointer`, but `AgentService.run()` and `stream()` (`app/agent/service.py:58-63`) never instantiate or pass one.
- **Duplicate/Bypassed Client Patterns (`frontend/src/App.tsx`):** Sandbox and math calls bypass `ApiClient` (`frontend/src/api/client.ts`) via inline `fetch()`, duplicating header/error handling.

---

## 2. System Architecture

### 2.1 Request Lifecycle
1. Browser/client hits FastAPI (`app/main.py`) via Vite proxy (`3000 -> 8000`) or SPA static mount (`8000`).
2. Middlewares execute: `CORSMiddleware` → `add_security_headers` (CSP, `X-Frame-Options: DENY`) → `add_request_timing` (`X-Response-Time-Ms`) → `slowapi` rate limiter (`200/min` default).
3. `get_current_user` (`app/identity/dependencies.py`) validates `Authorization: Bearer <jwt>` and resolves `User` from DB.
4. Router dispatches to service layer (`AgentService`, `KnowledgeService`, `ToolRegistry`, `ArtifactService`), which emits `AuditEvent` rows.

### 2.2 Model Routing & Agent Orchestration
- **TaskRouter (`app/routing/service.py`):** 10-stage deterministic/ML waterfall: manual role override → unsupported binary rejection → OCR vs Vision detection → tabular spreadsheet detection → PDF/DOCX document QA → code extension check → regex keyword boundary check → math/RAG signals → in-memory TF-IDF + LogisticRegression fallback (`app/routing/classifier.py`, fitted at startup with no `.pkl` files on disk).
- **LangGraph ReAct Loop (`app/agent/graph.py`):** `START -> route_node -> reason_node -> (should_continue) -> tool_node -> reason_node -> ... -> synthesize_node -> END`. Bounded by `max_iterations` (default 8, hard cap 15) and `_recursion_limit(max_iterations)` in `app/agent/service.py:30-32`. Supports native tool calls and regex/JSON fallback (`app/agent/parser.py`).

### 2.3 Ingestion, OCR, Retrieval & Citation Validation
- **Ingestion (`app/knowledge/service.py:147-250`):** Parses file (`app/knowledge/parsers/unified.py`), computes SHA-256 for dedup, chunks text (`app/knowledge/chunking.py`), batch-embeds via `OllamaProvider.embed` (`all-minilm:l6-v2` default), stores `KnowledgeDocument` + `DocumentChunk` in SQL, and optionally mirrors to Qdrant.
- **Retrieval (`app/knowledge/service.py:252-360`):** Embeds query, loads **all** `DocumentChunk` rows (filtered only by `collection_id`) into Python, computes NumPy cosine similarity + Python BM25, and blends via RRF (`0.6/(60+r_dense) + 0.4/(60+r_sparse)`).
- **Citation Validation (`app/agent/citation_validator.py`):** Verifies `[Source: ...]` against request-local `rag_search` `data.results` chunks, checks page numbers, verbatim quotes, numeric/unit-aware dimensional equivalence (`pint`-like canonical conversion), and lexical overlap; flags `UNCITED_RAG_CLAIM` and sanitizes failed responses.

### 2.4 Tool Execution & Sandbox Boundaries
- `ToolRegistry` (`app/tools/registry.py`) enforces `required_roles` per tool and logs every call via `emit_event`.
- `math_eval` (`app/tools/math_eval.py`) parses expressions via SymPy without Python `eval()`/`exec()`.
- `DockerSandbox` (`app/sandbox/docker_sandbox.py`) enforces fail-closed execution: refuses to run on host if Docker daemon is down; runs `python:3.11-slim` with `network_mode="none"`, `cap_drop=["ALL"]`, `security_opt=["no-new-privileges:true"]`, `mem_limit="512m"`, `pids_limit=50`, `user="1000:1000"`, and timeout.

### 2.5 Authentication, RBAC & Audit Logging
- `app/identity/service.py`: Bcrypt (work factor 12), constant-time dummy verification for unknown users, HS256 JWTs, SHA-256 hashed refresh tokens in `sessions` table, RFC 6238 TOTP 2FA, and account lockout (`5` failures → `900s`).
- `app/audit/service.py`: Append-only `audit_events` table recording auth, routing, tool execution, citation validation, and artifact creation.

### 2.6 Persistence & Data Flows
- **SQLite (`workspace/sovereign_workbench.db`)** is the default (`DATABASE_BACKEND=sqlite` in `app/config.py:35`); **PostgreSQL** (`psycopg` + `pgvector`) is supported via `DATABASE_BACKEND=postgres`.
- **Session Workspaces (`workspace/<session_id>/`)** store generated `.docx`/`.xlsx`/`.pptx`/`.pdf` artifacts and sandbox scripts/outputs.

---

## 3. Engineering Quality

1. **Vector Search Scalability Bottleneck (`app/knowledge/service.py:275-333`):** `KnowledgeService.search()` performs a full table/collection scan into Python memory and computes `np.dot()` in a loop rather than executing SQL `pgvector` `<=>` HNSW queries. Beyond ~10k–50k chunks, query latency and RAM usage will degrade linearly (`O(N)`).
2. **Embedding Dimension Mismatch (`app/knowledge/models.py:20` vs `app/knowledge/service.py:95`):** `EMBEDDING_DIM = 768` (`Vector(768)`) in the ORM model conflicts with the default `all-minilm:l6-v2` model (384 dimensions). This silently works in SQLite (`JSON` column) but will fail on PostgreSQL `pgvector` inserts unless `nomic-embed-text` is configured.
3. **Process-Local In-Memory State:** `BenchmarkService._active_runs` (`app/benchmarks/service.py:44`), `security_lab._jobs` (`app/security_lab/router.py:30`), and React `conversations` state (`frontend/src/App.tsx:79`) are non-distributed/ephemeral; multi-worker Uvicorn or page refreshes lose active state.
4. **Configuration & Deployment:** `app/config.py` properly fails fast if `JWT_SECRET_KEY` or `POSTGRES_PASSWORD` are missing/weak, and `app/database.py` fails fast if `postgres` is selected but unreachable. However, `Dockerfile`/Compose runtime behavior was **not verified** in this read-only audit.
5. **Test Coverage Gaps:** Unit/eval test coverage is strong (`327 passed, 1 skipped` observed in prior run), but live multi-user concurrency under PostgreSQL, live PaddleOCR/Docling/Garak execution, and `unit_02` frequency-speed paraphrase (`60 Hz` vs `3600 RPM`) remain unverified or known limitations.

---

## 4. Security & Sovereignty

1. **Knowledge Hub Tenant Isolation Gap (`app/knowledge/router.py` & `service.py`):** While `reassign_document`, `delete_document`, and `trigger_reindex` check `doc.user_id != current_user.id`, `search`, `list_documents`, `get_knowledge_document`, `list_document_chunks`, and `get_chunk_detail` do **not** filter by `user_id` — any authenticated user can read and search another user's ingested documents.
2. **Artifact Session Ownership Edge Case (`app/artifacts/router.py:27-35`):** `_verify_session_ownership` queries `AuditEvent.user_id` for `resource_id == session_id` and only raises `403` when `owner_id is not None and str(owner_id) != str(current_user.id)`. A fresh or un-audited `session_id` (`owner_id is None`) bypasses ownership checks.
3. **Outbound Network & Offline Operation:**
   - `OllamaProvider._validate_local_target()` (`app/models/ollama.py:44-52`) blocks non-local Ollama URLs.
   - `STRICT_OFFLINE` does **not** enforce application-wide egress (`app/main.py:68-72`); `app/network/offline_guard.py` is unused and `urllib`-only.
   - **Verdict:** Offline operation is **possible** when local Ollama models, local OCR (`tesseract`/pre-provisioned `paddleocr`), and local DB are pre-staged, **provided** OS/container firewall rules block outbound traffic externally.
4. **File Handling & Sandbox:** Upload extension allowlist (`ALLOWED_EXTENSIONS`), size cap (`50 MB`), `validate_workspace_path` traversal guards, and fail-closed `DockerSandbox` are well-structured; Docker runtime isolation was not re-tested in this read-only pass.
5. **Prompt Injection & Tool Abuse:** `CitationValidator` prevents fabricated citations from surviving sanitization, and `ToolRegistry` enforces RBAC per tool; however, there is **no** human-in-the-loop approval gate before `code_sandbox` or `doc_gen` execution, and indirect prompt injection inside ingested PDFs/DOCX files is not scrubbed prior to LLM context assembly.

---

## 5. Product Gap Analysis (10 Core Capabilities)

| Capability | Current State | Key Gap |
| :--- | :--- | :--- |
| **1. Industrial Knowledge Graph** | **Missing** | Flat chunk vector store only; no entity/relation extraction or graph traversal. |
| **2. Equipment & Asset Relationship Understanding** | **Missing** | Assets exist only as text in documents or static UI copy; no asset registry or parent-child hierarchy (Plant → Unit → Subcomponent). |
| **3. Multimodal Document Understanding** | **Partial** | Image/PDF OCR (`tesseract`/`vision`) and table parsing exist, but no unified layout-graph linking P&IDs/diagrams to asset IDs. |
| **4. Reliable Multi-Step Agent Execution** | **Partial** | Bounded LangGraph ReAct loop works, but lacks persistent conversation checkpointing (`checkpointer=None`) and structured plan-verify recovery. |
| **5. Engineering Calculations & Unit-Aware Reasoning** | **Strong / Partial** | SymPy `math_eval` + unit-aware `CitationValidator` implemented; cross-unit lexical paraphrase (`60 Hz` vs `3600 RPM`) still fails lexical screen (`unit_02`). |
| **6. Contradiction & Uncertainty Detection** | **Partial** | `CitationValidator` detects conflicting numbers/units against retrieved chunks, but `KnowledgeService` does not detect cross-document contradictions at ingestion/retrieval time. |
| **7. Human Approval Workflows (HITL)** | **Missing** | No pause/resume approval gate for high-impact tool calls (`code_sandbox`, file writes, or maintenance recommendations). |
| **8. Explainable Decision Traces** | **Partial** | SSE streams `route`, `tool_call`, `tool_result`, and citation details in-session, but traces are not persisted for post-hoc replay. |
| **9. Security & Data Sovereignty Verification** | **Partial** | Strong auth/RBAC/audit & loopback Ollama checks, but Knowledge Hub read/search lacks tenant isolation and no OS/egress verification probe exists. |
| **10. Enterprise Administration & Observability** | **Partial** | Basic `/health`, `/ready`, `BenchmarkDashboard`, and `IntegrationConsole` exist; no live Prometheus/OpenTelemetry metrics, user management UI, or audit log explorer UI. |

---

## 6. Target Architecture

Keep the **modular monolith** in FastAPI (`app/`) — avoid splitting into microservices, which adds operational overhead in on-premise plants.

- **Retain:** FastAPI core, `app/identity/` (JWT + TOTP + RBAC), `app/audit/`, `app/routing/` waterfall, `app/tools/math_eval.py`, `app/sandbox/docker_sandbox.py`, `app/artifacts/`, and React + TypeScript frontend shell.
- **Refactor:**
  1. `app/knowledge/service.py` & `models.py`: Align `Vector(dim)` with active embedding model (configurable `EMBEDDING_DIM`), push dense similarity into native PostgreSQL `pgvector` (`<=>`) or Qdrant while keeping BM25 over bounded top-K candidates, and enforce `user_id` / `tenant_id` ACLs on all read/search endpoints.
  2. `app/agent/service.py` & `graph.py`: Wire LangGraph `AsyncPostgresSaver` / SQLite checkpointer for durable multi-turn state and HITL `interrupt()`.
  3. `app/artifacts/router.py`: Fail closed on unknown `session_id` ownership and tie sessions to a first-class `ConversationSession` table.
  4. `frontend/src/App.tsx`: Consolidate all API calls into `ApiClient` and fetch live model inventory from `/api/v1/models` instead of hardcoding `LOCAL_MODELS`.
- **Replace / Remove:** Remove dead `app/network/offline_guard.py` (replace with startup egress/DNS self-test probe + deployment network-policy docs) and fix `app/main.py` docstring or implement real HTTP audit middleware.
- **Newly Introduce:**
  1. `app/assets/` (Asset Registry & Lightweight Relational/Property Graph in SQL — `Asset`, `AssetRelation`, `DocumentAssetLink`).
  2. `app/sessions/` (Persistent conversations, saved decision traces, and HITL pending approval queue).
  3. `app/admin/` (Admin API for user lifecycle, audit log search, and live Ollama/Docker telemetry).

---

## 7. Dependency-Aware Development Strategy

### Phase 1: Security, Tenant Isolation & Schema Alignment
- **Objective:** Close tenant-isolation and vector-dimension correctness bugs before scaling.
- **User-Facing Outcome:** Strict per-user/department isolation in Knowledge Hub & Artifacts; reliable PostgreSQL + `pgvector` indexing.
- **Architectural Changes:** Add `user_id`/visibility ACL filters to `KnowledgeService.search`, `list_documents`, `get_document`, `list_document_chunks`; fail-closed `_verify_session_ownership`; align `EMBEDDING_DIM` with configured embedding model; remove dead `offline_guard.py`.
- **Dependencies:** None.
- **Risks:** Existing test fixtures using `user_id=None` must be explicitly scoped as `"shared"` or owned by test user.
- **Acceptance Criteria:** Cross-tenant search/chunk-read returns 0 foreign chunks / `403`; PostgreSQL `pgvector` ingestion + `<=>` search passes integration tests.
- **Required Tests:** Multi-tenant API isolation tests (`pytest`), PostgreSQL `pgvector` round-trip test.
- **Demo Scenario:** Two users (`suraj_eng`, `inspector_2`) upload separate manuals; verify neither can search or inspect the other's private collection while `admin` can audit both.

### Phase 2: Durable Sessions, Checkpointing & Decision Trace Persistence
- **Objective:** Persist conversations, LangGraph checkpoints, and explainable decision traces in SQL.
- **User-Facing Outcome:** Chat history, tool traces, and citations survive page reloads and server restarts.
- **Architectural Changes:** Wire LangGraph checkpointer in `AgentService`; add `Conversation` and `AgentTrace` tables + `/api/v1/sessions` endpoints; update `App.tsx` to load/save threads from backend.
- **Dependencies:** Phase 1.
- **Risks:** SQLite write-locking under concurrent SSE streams (mitigated by WAL mode or PostgreSQL).
- **Acceptance Criteria:** Reloading browser restores full message history, citations, and expandable tool trace.
- **Required Tests:** `pytest` session persistence & checkpoint resume tests; frontend build.
- **Demo Scenario:** Run a multi-step RAG + SymPy query, refresh browser, reopen thread from sidebar, and inspect persisted citations.

### Phase 3: Native Vector Scalability & Cross-Document Contradiction Detection
- **Objective:** Eliminate `O(N)` full-table Python vector scans and detect conflicting specs across documents.
- **User-Facing Outcome:** Sub-50ms retrieval on large corpora and explicit contradiction alerts when two manuals disagree.
- **Architectural Changes:** Push top-K dense retrieval to `pgvector` `<=>` (with SQLite fallback for local dev); add contradiction detector comparing extracted `Quantity` values across retrieved chunks from distinct sources.
- **Dependencies:** Phase 1.
- **Risks:** Score calibration shift between exact Python cosine and HNSW approximate search.
- **Acceptance Criteria:** Retrieval latency <100ms on 5,000+ chunks; conflicting spec values trigger `CONFLICTING_SOURCES` warning.
- **Required Tests:** Synthetic 5k-chunk benchmark; contradiction unit/integration tests.
- **Demo Scenario:** Upload `manual_v1.pdf` (`450 Nm`) and `manual_v2.pdf` (`500 Nm`); query torque limit and observe explicit conflict warning citing both revisions.

### Phase 4: Industrial Asset Registry & Knowledge Graph
- **Objective:** Model plant equipment hierarchies and link documents/telemetry to specific asset IDs.
- **User-Facing Outcome:** Asset-scoped AI queries (e.g., *"Show all manuals, limits, and past faults for TG-8500"*).
- **Architectural Changes:** Introduce `app/assets/` (`Asset`, `AssetRelation`, `DocumentAssetLink`) in SQL; add asset entity linking during ingestion and an asset graph filter in `rag_search`.
- **Dependencies:** Phase 2 & Phase 3.
- **Risks:** Entity-linking false positives on generic component names.
- **Acceptance Criteria:** Queries scoped to `asset_id` retrieve linked manuals, child components, and operating limits accurately.
- **Required Tests:** Asset graph traversal & asset-scoped RAG `pytest` suite.
- **Demo Scenario:** Select `TG-8500` in Operations Center → open linked P&ID/manual → run asset-scoped root-cause query.

### Phase 5: Human-in-the-Loop (HITL) Approvals & Enterprise Admin Console
- **Objective:** Add approval gates for high-risk actions and live observability/administration.
- **User-Facing Outcome:** Engineers approve/reject `code_sandbox` or deliverable actions before execution; admins inspect live Ollama models, audit logs, and user roles in-app.
- **Architectural Changes:** LangGraph `interrupt()` before high-risk tools + `/api/v1/agent/approve`; `/api/v1/models` live Ollama proxy; `/api/v1/admin/audit` & user management UI.
- **Dependencies:** Phase 2 (requires durable checkpointer).
- **Risks:** Hung pending approvals if user abandons session (add TTL expiration).
- **Acceptance Criteria:** High-risk tool pauses execution until approved; rejecting aborts cleanly with audit log entry.
- **Required Tests:** HITL pause/approve/reject `pytest` tests; admin RBAC tests; `npm run build`.
- **Demo Scenario:** Ask agent to run a diagnostic script → UI prompts for engineer confirmation → approve → Docker sandbox executes and logs decision.
