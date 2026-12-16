# ADAMN Academic Documentation Alignment Guide (Phase I -> Current Implementation / Phase II)

This guide maps sections of the Phase I Project Report (*"Sovereign On-Premise Agentic AI Workbench using Open-Weight Multimodal LLMs for Confidential Industrial Work"*, JNTUH / MLRS, 2026-27) to the actual implemented codebase on branch `feat/adamn-master-build`.

> **Readiness Framing Rule:** Describe ADAMN as **ready for supervised academic demonstration and controlled local synthetic-data testing**, and **not certified for confidential industrial production deployment** without independent network egress enforcement, multi-tenant access audits, TLS, and operational recovery testing.

---

## 1. Front Matter, Abstract & Abbreviations

- **Title & Scope Alignment (Page i, Abstract Page xi):**
  - Keep the industrial confidential inspection domain as the primary validation case study, while noting that the implemented workbench is a general-purpose sovereign AI environment supporting document QA, data analytics, coding, multimodal inspection, and artifact exports.
- **Abstract Additions:**
  - Add coverage of deterministic tabular telemetry profiling (interactive charts with per-session state persistence), Human-in-the-Loop (HITL) supervisor approvals, real-time SSE token streaming with server-side cancellation, and structured evaluation suites.
- **List of Abbreviations Additions (Page x):**
  - Add `CORS`, `CSP`, `CSV`, `DOCX`, `HITL`, `JSON`, `pgvector`, `PPTX`, `RRF` (Reciprocal Rank Fusion), `SHA-256`, `SSE` (Server-Sent Events), `VRAM`, and `XLSX`.

---

## 2. Chapter 1 & Chapter 2 Updates

- **§1.4.4 Deployment and Hardware Scope:**
  - Document the verified development hardware configuration: **NVIDIA GeForce RTX 5050 Laptop GPU (8 GB VRAM)**, **24 GB system RAM**, **AMD Ryzen AI 7 350**, **Windows 11**, configured with `ollama_vram_budget_mb = 7500` and `ollama_single_heavy_model = True` in `app/config.py`.
- **§2.4 Novelty & §2.5.1 Hybrid Retrieval:**
  - Specify **Reciprocal Rank Fusion (RRF, $k = 60$)** merging dense vector similarity (`all-minilm:l6-v2`, 384 dimensions) and sparse lexical retrieval (BM25).
  - Highlight deterministic safeguards separated from generative LLM output: `CitationValidator` (`app/agent/citation_validator.py`) for post-generation claim/numeric/unit verification and `pandas`/`NumPy` deterministic telemetry profiling (`app/analytics/service.py`).

---

## 3. Chapter 3 Corrections & Expansions (Technical Architecture)

### 3.1 Inference Runtime Correction (§3.5.2)
- **Correction:** Remove references to `vLLM` as an active serving option unless clearly placed under **Chapter 5 (Future Scope)**.
- **Implemented Runtime:** Only `OllamaProvider` (`app/models/ollama.py`) is implemented, enforcing loopback/local hostnames (`127.0.0.1`, `localhost`, `::1`, `ollama`, `host.docker.internal`).
- **Configured Open-Weight Models (`models_config.json`):**
  - `reasoning` & `coding`: `llama3.2:latest` (`131072` context window)
  - `vision` & `ocr`: `qwen3.5:4b` (`32768` context window, `supports_thinking: true`)
  - `embedding`: `all-minilm:l6-v2` (384-dimensional embeddings)
- **GPU VRAM Lifecycle (`app/models/lifecycle.py`):** Polls Ollama `/api/ps` and `nvidia-smi` to serialize heavy model swaps within the 8 GB VRAM budget while keeping lightweight embedding models resident.

### 3.2 Unified Database Schema Correction (§3.10.1 & Figure 3.6)
- **Correction:** Do **not** describe the system as splitting vectors in PostgreSQL and audit logs in SQLite. ADAMN uses **one unified configurable relational database per deployment** via async SQLAlchemy (`sqlite+aiosqlite` for standalone local demos/practice, OR `PostgreSQL 16 + pgvector` for containerized pilot deployments via Alembic migrations `0001`–`0005`).
- **Actual 18 ORM Tables:**
  - *Identity & Multi-Tenancy:* `users`, `sessions`, `organizations`, `workspaces`, `workspace_memberships`
  - *Chat & Session Persistence:* `workbench_sessions`, `workbench_messages` (including `chart_state_json`)
  - *Knowledge & Vision:* `knowledge_collections`, `knowledge_documents`, `document_chunks`, `ingestion_jobs`, `vision_inspections`
  - *Workflows, Governance & Evaluation:* `industrial_assets`, `asset_telemetry`, `investigations`, `approval_requests`, `benchmark_runs`, `audit_events`

### 3.3 UI Architecture Expansion (§3.11 & Figure 3.9)
Replace/expand the 2-pane Phase I wireframe with the implemented **8-group navigation architecture (16 modules)** in `frontend/src/App.tsx` built on **React 19, TypeScript 5.7, Vite 6, and Tailwind CSS v4** with a zero-CDN `MarkdownRenderer` (`frontend/src/components/MarkdownRenderer.tsx`) and strict Content Security Policy (`img-src 'self' data: blob:;`):

1. **AI Chat:** Persistent sessions, rename/delete/search, SSE token streaming (`token`, `token_reset`), `<think>` suppression, server-side cancellation (`POST /api/v1/agent/cancel`), interactive citation badges + drawer, file attachments, export to Deliverables.
2. **Overview:** `OperationsOverview` showing live API/DB/Ollama status, GPU telemetry, pending approvals, and recent deliverables/activity.
3. **Knowledge Hub:** Collection creation/editing, multi-format ingestion (`PDF`, `DOCX`, `TXT`, `MD`, `HTML`, `CSV`, `XLSX`, code, images), async ingestion queue with retry/recovery (`ingestion_jobs`), chunk inspector, and hybrid evidence search.
4. **Workflows & Tasks:** Supervisor `ApprovalsConsole` (HITL governance), `IncidentInvestigation` (asset evidence + PDF export), `AssetRegistry`, and `PipelineInspector`.
5. **Data & Files:** `TelemetryAnalyzer` + `DatasetChart` (up to `200,000`-row deterministic `pandas`/`NumPy` profiling; interactive `Line`, `Bar`, `Area`, `Pie` charts with hover crosshairs/tooltips and per-session persistence), `VisionStudio` (OCR extraction + persistent human review history), and `Tools & Math` calculator / optional Docker Python runner.
6. **Deliverables:** Filterable, sortable, paginated workspace artifact library with rich previews and authenticated downloads/deletion (`DOCX`, `XLSX`, `PPTX`, `PDF`, `Markdown`, `CSV`).
7. **Security & Audit:** `ObservabilityConsole`, `BenchmarkDashboard` (`Evaluations`), and personal security (`Governance` TOTP/account view for non-admins).
8. **Administration (`ADMIN` only):** `GovernanceConsole` (RBAC users/workspaces), `ModelManager`, and `IntegrationConsole`.

### 3.4 Routing, Agent Graph & 8 Registered Tools (§3.9, §3.12, §3.13)
- **3-Stage Waterfall `TaskRouter` (`app/routing/service.py`):**
  - *Stage 0:* Explicit role override, unsupported binary refusal, multimodal image/OCR detection, spreadsheet detection, document QA detection.
  - *Stages 1–2:* Code file metadata detection + heuristic keyword/regex multi-intent planner (`doc_gen`, `spreadsheet`, `rag_search`, coding, `math_eval`, `schematic_gen`).
  - *Stage 3:* In-memory TF-IDF + Logistic Regression ML classifier fallback.
- **LangGraph Execution (`app/agent/graph.py`):** Bounded state graph (`route_node` -> `reason_node` -> `tool_node` / `retry_node` -> `synthesize_node`), empty-KB omission of `rag_search` on ordinary non-document chat, active chart-context injection, and deterministic `CitationValidator` (`[!CAUTION]` banner emission when claims lack retrieved source support).
- **8 RBAC-Gated Tools (`app/tools/`):** `rag_search`, `math_eval` (AST-parsed), `spreadsheet` (CSV/XLSX query + summary + CSV formula-injection neutralization), `ocr_extract` (`pypdfium2` + `qwen3.5:4b` or optional Tesseract), `code_sandbox` (Docker `python:3.11-slim`, `network_mode=none`, `512m` memory cap, `15s` timeout), `doc_gen` (DOCX/XLSX/PPTX/PDF/Markdown), `file_io`, and `schematic_gen` (conceptual/source-verified Mermaid & SVG diagrams).
- **Optional Integrations (Disabled by Default):** `Docling`, `PaddleOCR`, `Qdrant`, and `garak` adapters exist for offline-provisioned environments; native parsing (`native`), `tesseract`/`qwen3.5:4b` OCR, and SQL retrieval are the verified defaults.

---

## 4. Chapter 4 Updates: Advantages, Measured Results & Honest Limitations

- **When converting to Phase II / Final Report, update §4.2.1–§4.2.2** with dated quantitative reports (`eval/reports/`):
  - **Held-Out Routing Benchmark (`eval/reports/held_out_routing_report.md`):** `35/35` (`1.0000` accuracy, Macro F1 `1.0000`) across 7 routing classes.
  - **Live & Deterministic Quantitative Suites (`eval/reports/quantitative_eval_report.md`, `eval/reports/live_e2e_quantitative.md`):** Live `qwen3.5:4b` OCR across 4 industrial fixtures recorded `0.0442` Micro CER and `0.0791` Macro CER (`0.0000` CER and `1.00` keyword recall on `table_pump_telemetry.png`); deterministic grounding verification scored `1.0000` hallucination detection on 7 labeled cases; RAG fixture evaluation recorded `Recall@3 = 0.8000` (`MRR = 0.4000`).
  - **End-to-End Acceptance & Verification Logs:** Reference `docs/WORKBENCH_REVIEW_2026-12-16.md` and `README.md` for current `pytest`, `Ruff`, `Mypy`, frontend build, Docker sandbox (`12/12`), and SQLite/PostgreSQL Chromium Playwright acceptance counts.
- **Keep Transparent Limitations in §4.2:**
  1. Host-level air-gap / zero-egress firewall enforcement is outside application scope (Docker sandbox enforces `network_mode=none`, but Ollama startup exhibited update check activity in host logs).
  2. Interrupted-upload restart recovery is validated on single-process SQLite; distributed multi-worker PostgreSQL recovery requires additional worker state coordination.
  3. Deterministic citation checks verify source names, page tags, numeric values, and lexical overlap—not full semantic entailment—and flagged investigation citations still require human review.
  4. On Windows, symlink escape test execution requires elevated OS symlink privileges and skips when unavailable.

---

## 5. Chapter 5 Status Mapping (Prevent Listing Implemented Features as Unbuilt)

| Phase I Section | Topic | Updated Status |
|---|---|---|
| **5.1.1–5.1.3** | Reference collection, identifiers, tables/diagrams | *Partially built:* 4 OCR fixtures evaluated, Vision Studio structured extraction, CSV/XLSX profiling, `schematic_gen`. CAD drawing topology parsing remains **Future Scope**. |
| **5.1.4** | Document revision & effective-date awareness | **Remains Future Scope.** |
| **5.1.5** | Human review view for extracted OCR fields | *Implemented:* `VisionStudio` persists OCR results alongside source image review. |
| **5.2.1–5.2.2** | Retrieval & routing quantitative evaluation | *Implemented:* Held-out routing (`35/35`), deterministic/live eval runners, and `BenchmarkDashboard`. Large-scale corpus expansion remains **Future Scope**. |
| **5.2.4** | Network & multi-user isolation testing | *Partially built:* Cross-user API isolation and Docker `12/12` sandbox isolation pass; host firewall packet verification remains **Future Scope**. |
| **5.2.5** | Automated export inspection & validation | *Implemented:* Playwright + backend assertions inspect DOCX/XLSX/PPTX/PDF contents. |
| **5.2.7** | Interrupted job recovery | *Implemented (SQLite):* Interrupted jobs transition to `failed` / `Interrupted` on restart (`check_ingestion_restart.py`). Multi-worker PostgreSQL recovery remains **Future Scope**. |
| **5.2.6 & 5.2.8** | External ERP/PLM connectors & quantized model sweep / `vLLM` | **Remain Future Scope.** |
