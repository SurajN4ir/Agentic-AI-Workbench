# ADAMN — Sovereign On-Premise Agentic AI Workbench

> **Readiness Disclosure:** ADAMN is ready for **supervised academic demonstration and controlled local synthetic-data testing**. It is **not certified for confidential industrial production deployment** without independent host/network egress enforcement, multi-tenant access audits, TLS, and operational recovery testing.

**Academic Title:** *Sovereign On-Premise Agentic AI Workbench using Open-Weight Multimodal LLMs for Confidential Industrial Work*
**Primary Guides:** [SUBMISSION.md](SUBMISSION.md) · [DEPLOYMENT.md](DEPLOYMENT.md) · [docs/WORKBENCH_REVIEW_2026-12-16.md](docs/WORKBENCH_REVIEW_2026-12-16.md) · [docs/PHASE_II_REPORT_UPDATES.md](docs/PHASE_II_REPORT_UPDATES.md)

---

## Overview

**ADAMN** is a local-first agentic AI workbench built for document analysis, telemetry inspection, multimodal OCR, bounded code execution, and grounded report generation using open-weight models served by a local **Ollama** runtime. All core inference, hybrid retrieval, and artifact generation run locally without external LLM APIs.

Configuration of a loopback Ollama endpoint alone does not guarantee host-level zero network egress. Host firewall controls, TLS termination, and deployment network policies must be configured and verified independently for sensitive environments.

---

## Supported Features

The React UI (`frontend/src/App.tsx`) organizes 16 views into **8 primary navigation groups**:

1. **AI Chat**
   - Real-time Server-Sent Events (SSE) token streaming (`token`, `token_reset`), `<think>` suppression, and server-side task cancellation (`POST /api/v1/agent/cancel`).
   - Zero-CDN Markdown rendering (`MarkdownRenderer.tsx`) with tables, GitHub-style alert callouts, syntax-highlighted code blocks, and copy/save actions.
   - Clickable inline source citations opening the interactive chunk inspector drawer.
   - Persistent chat sessions, search, rename, delete (retaining files when uploaded), and active chart-context sharing.
2. **Overview (`Operations Center`)**
   - Live API, database, Ollama, GPU/VRAM, pending approval, and recent deliverable status.
3. **Knowledge Hub**
   - Workspace-isolated ingestion for `PDF`, `DOCX`, `TXT`, `MD`, `HTML`, `CSV`, `XLSX`, images, and code files.
   - Collection create/edit management, asynchronous background ingestion tracking (`ingestion_jobs`) with retry and SQLite interrupted-job startup recovery, chunk inspection, and hybrid search.
   - **Hybrid Retrieval (RRF):** Combines dense embeddings (`all-minilm:l6-v2`, 384-dim via SQLite / `pgvector`) and sparse BM25 matching with Reciprocal Rank Fusion ($k = 60$).
4. **Workflows & Tasks**
   - **Human-in-the-Loop Approvals:** Supervisor approve/reject queue for sensitive outputs and investigations.
   - **Incident Investigation:** Evidence-grounded asset investigation with PDF export.
   - **Asset Registry & Pipeline Inspector:** Asset telemetry records and routing/execution inspection.
5. **Data & Files**
   - **Data & Telemetry:** Deterministic `pandas`/`NumPy` profiling up to `200,000` rows (mean, median, std, missing counts, trend slope, IQR/`|z|>3` outliers, Pearson correlations) paired with interactive `Line`, `Bar`, `Area`, and `Pie` charts (`1,000` rows × `48` cols preview), smooth hover crosshairs/tooltips, and per-session DB chart state persistence (`chart_state_json`).
   - **Vision & OCR (`VisionStudio`):** Local vision/OCR transcription (`qwen3.5:4b` or optional Tesseract) with side-by-side image preview and persistent verification history.
   - **Tools & Math (`Calculations`):** AST-verified `math_eval` calculator and optional Docker-isolated Python sandbox.
6. **Deliverables**
   - Validated generation, format filtering, sorting, pagination (`12/page`), rich previews, deletion, and authenticated downloads for `DOCX`, `XLSX`, `PPTX`, `PDF`, `Markdown`, and `CSV` artifacts.
7. **Security & Audit**
   - **Observability:** Relational `audit_events` trail tracking authentication, tool calls, cancellations, and citation validator flags.
   - **Evaluations:** Built-in scenario runner (`app/benchmarks/`) and evaluation views.
8. **Administration (`admin` role)**
   - **Governance:** RBAC user/role management (`admin`, `engineer`/`analyst`, `user`), workspace membership views, and TOTP MFA setup.
   - **Model Manager:** Local Ollama inventory, role assignments (`models_config.json`), and GPU VRAM lifecycle status.
   - **Security & Integrations:** Local containment diagnostics and optional adapters.

### Orchestration, Routing & Tool Suite

- **3-Stage Waterfall `TaskRouter` (`app/routing/service.py`):**
  - *Stage 0:* Explicit role overrides, unsupported extension rejection, multimodal image/OCR routing, tabular CSV/XLSX routing, document QA routing.
  - *Stages 1–2:* Code metadata inspection + multi-intent regex/keyword planner (`doc_gen`, `spreadsheet`, `rag_search`, `coding`, `math_eval`, `schematic_gen`).
  - *Stage 3:* In-memory TF-IDF + Logistic Regression classifier fallback.
- **LangGraph State Machine (`app/agent/graph.py`):** Bounded `route_node -> reason_node -> tool_node / retry_node -> synthesize_node`, empty-KB suppression of `rag_search` on ordinary chat, and deterministic `CitationValidator` (`app/agent/citation_validator.py`) emitting `[!CAUTION]` disclosures when claims lack source support.
- **8 Registered RBAC Tools (`app/tools/`):** `rag_search`, `math_eval`, `spreadsheet`, `ocr_extract`, `code_sandbox`, `doc_gen`, `file_io`, and `schematic_gen`.

---

## System Architecture

```mermaid
flowchart TD
    subgraph Browser["Browser Client (React 19 + TypeScript + Vite 6 + Tailwind v4)"]
        UI["8-Group Workbench UI\n(Chat, Overview, Knowledge, Workflows, Data & Files, Deliverables, Audit, Admin)"]
        SSE["SSE Token Stream + Cancel Client"]
        Charts["Interactive SVG Telemetry Charts + Citation Drawer"]
    end

    subgraph Backend["FastAPI Sovereign Backend"]
        Auth["JWT Auth + RBAC + TOTP MFA"]
        Router["3-Stage Waterfall TaskRouter"]
        Graph["LangGraph Agent (route -> reason -> tool / retry -> synthesize)"]
        Validator["Deterministic CitationValidator & Pandas Profiler"]
        Tools["8 RBAC Tools (rag_search, math_eval, spreadsheet, ocr_extract, doc_gen, file_io, schematic_gen, code_sandbox)"]
        DB[("Unified Relational DB\n(SQLite+aiosqlite OR PostgreSQL 16 + pgvector)")]
    end

    subgraph LocalRuntime["Local Services"]
        Ollama["Ollama HTTP Loopback (127.0.0.1:11434)\nllama3.2:latest | qwen3.5:4b | all-minilm:l6-v2"]
        Docker["Docker Sandbox (python:3.11-slim)\nnetwork_mode=none | 512m RAM | 15s timeout"]
    end

    Browser <-->|"REST + SSE (Same-Origin / CORS)"| Backend
    Router --> Graph
    Graph <--> Ollama
    Graph --> Tools
    Tools --> Validator
    Tools --> Docker
    Backend <--> DB
```

---

## Interface Previews

Captured locally against synthetic demo data (`demo_assets/P402_limits.txt` and `demo_assets/P402_readings.csv`) on local Ollama inference:

### 1. Grounded AI Chat & Citation Verification
![ADAMN AI Chat with Verified Citation Badge](docs/screenshots/01_chat_citations.png)

### 2. Knowledge Hub & Chunk Provenance
![ADAMN Knowledge Hub Collection and Indexed Document](docs/screenshots/02_knowledge_hub.png)

### 3. Data & Telemetry Interactive Charting
![ADAMN Interactive Telemetry Chart with Hover Crosshair Tooltip](docs/screenshots/03_telemetry_charts.png)

---

## Hardware Requirements

| Component | Minimum Specification | Verified Development Environment |
|---|---|---|
| **Operating System** | Windows 10/11 x64 or Ubuntu 22.04+ | Windows 11 Home x64 |
| **Processor** | 6+ core x64 CPU | AMD Ryzen AI 7 350 |
| **System Memory** | 16 GB RAM | 24 GB RAM |
| **GPU / VRAM** | NVIDIA GPU with 6+ GB VRAM (CUDA) | NVIDIA GeForce RTX 5050 Laptop GPU (8 GB VRAM) |
| **Inference Runtime** | Ollama (loopback service) | Local Ollama on `127.0.0.1:11434` (`ollama_vram_budget_mb = 7500`, `ollama_single_heavy_model = true`) |
| **Python Runtime** | Python 3.11.x | Python 3.11.15 |
| **Node.js Runtime** | Node.js 18+ & npm 9+ | Node.js 24.x (Vite 6 build) |

---

## Ollama Model Setup

Install Ollama locally, start the service with cloud features disabled, and pull the configured models referenced by [models_config.json](models_config.json):

```powershell
$env:OLLAMA_NO_CLOUD = "1"
ollama serve
```

In another terminal, pull the default models:

```powershell
ollama pull llama3.2:latest     # reasoning & coding (131072 ctx)
ollama pull qwen3.5:4b          # vision & OCR (32768 ctx)
ollama pull all-minilm:l6-v2    # 384-dim dense embeddings
```

Verify installed tags:

```powershell
ollama list
```

*(Note: `qwen3:8b` is optionally supported in `models_config.json` environments when pulled, while `llama3.2:latest`, `qwen3.5:4b`, and `all-minilm:l6-v2` are the active defaults. `vLLM` is not implemented.)*

---

## Docker Requirements

- **Docker Desktop (Linux containers)** is required for:
  1. Isolated Python execution via `code_sandbox` (`docker pull python:3.11-slim`, running with `--network none`, `512m` memory limit, and `15s` timeout).
  2. PostgreSQL + `pgvector` E2E verification and containerized Compose deployments (`pgvector/pgvector:pg16`).
- If `SANDBOX_ENABLED=false` (e.g., training mode or container-less Compose backend), the `Calculations` AST calculator (`math_eval`) remains active while `code_sandbox` is safely disabled.

---

## Installation & Startup Instructions

### 1. Clone and Create Python Virtual Environment

```powershell
git clone https://github.com/SurajN4ir/Agentic-AI-Workbench.git "D:\AGENTIC AI MAJOR PROJECT"
cd "D:\AGENTIC AI MAJOR PROJECT"
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.in
```

### 2. Configure `.env`

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Generate independent random secrets for `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` in `.env` (required even when running SQLite):

```powershell
.venv\Scripts\python.exe -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_hex(32)); print('POSTGRES_PASSWORD=' + secrets.token_hex(32))"
```

Key local settings in `.env`:

```ini
APP_ENV=production
DEBUG=false
STRICT_OFFLINE=false
OLLAMA_BASE_URL=http://127.0.0.1:11434
DATABASE_BACKEND=sqlite
SQLITE_DB_PATH=workspace/sovereign_workbench.db
WORKSPACE_DIR=workspace
```

### 3. Build the Frontend & Seed First Admin

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.venv\Scripts\python.exe -m scripts.setup_admin
```

*(For PostgreSQL deployments, run `.venv\Scripts\alembic.exe upgrade head` before `setup_admin`.)*

### 4. Start the Application

Use one launcher at a time against a single SQLite workspace:

- **Fresh Disposable Demo (`http://127.0.0.1:8002`):** Double-click `START_DEMO.bat`. Creates a clean synthetic workspace under `eval/.completion-demo-*` and prints a random `demo` password in the console.
- **Persistent Practice Mode (`http://127.0.0.1:8003`):** Double-click `START_PRACTICE.bat` (prompts once to set your `demo` password under `eval/.completion-practice`).
- **Role-Based Training Mode (`http://127.0.0.1:8004`):** Double-click `START_TRAINING.bat` (seeds `admin`, `analyst`, and `user` accounts).
- **Direct Persistent Local Server (`http://127.0.0.1:8000`):**
  ```powershell
  .venv\Scripts\python.exe -u -m scripts.serve --port 8000
  ```
- **Containerized PostgreSQL Pilot:** See [DEPLOYMENT.md](DEPLOYMENT.md) for the full `docker compose` sequence using `pgvector/pgvector:pg16`, Nginx frontend, and Alembic migrations `0001`–`0005`.

### 5. Optional Integrations (Disabled by Default)

Optional adapters (`Docling`, `PaddleOCR`, `Qdrant`, `garak`) require explicit environment flags (`DOCUMENT_PARSER_BACKEND=docling`, `OCR_ENGINE=paddleocr`, `QDRANT_ENABLED=true`, `GARAK_PYTHON_EXECUTABLE`) and locally pre-provisioned assets. Native parsing, Tesseract/`qwen3.5:4b` OCR, and SQL hybrid retrieval remain the tested defaults. See [SUBMISSION.md](SUBMISSION.md) and [eval/reports/open_source_integrations_report.md](eval/reports/open_source_integrations_report.md).

---

## Verified Tests & Quality Checks

| Check | Scope & Condition | Latest Verified Result |
|---|---|---|
| **Python `pytest` Suite** | Full unit, integration, routing, tool & security suite | **396 passed, 1 skipped, 0 failed** (`tests/test_tools/test_adversarial_security.py:71` skipped: Windows symlink privilege) |
| **SQLite Playwright E2E** | `scripts/submission_check.py` against local Ollama | **19/19 passed** (`interrupted_job_startup` + 18 browser checks, `0` console/HTTP errors) |
| **PostgreSQL `pgvector` E2E** | `scripts/submission_check.py --postgres` (`pgvector:pg16`, Alembic `0001`–`0005`) | **19/19 passed** (`calculator_only` + 18 browser checks, `0` errors) |
| **Static Analysis (`Ruff` & `Mypy`)** | `app/`, `tests/`, `scripts/` | **Passed** (`0` Ruff errors; `0` Mypy issues across 113 source files) |
| **Frontend Lint & Production Build** | `oxlint`, `tsc -b`, `vite build` | **Passed** (`0` warnings/errors across 25 files; `dist/` build exited `0`) |
| **Docker Sandbox Verification** | `scripts/verify_docker_sandbox_runtime.py` (`python:3.11-slim`, `--network none`) | **12/12 passed** |

The following verification commands are maintained in the repository (detailed logs in [docs/WORKBENCH_REVIEW_2026-12-16.md](docs/WORKBENCH_REVIEW_2026-12-16.md)):

```powershell
# 1. Full Python test suite
$run = "eval/.completion-pytest-" + [guid]::NewGuid()
.venv\Scripts\python.exe -m pytest -rs --basetemp "$run/tmp"

# 2. Backend lint & static type checking
.venv\Scripts\ruff.exe check app tests scripts/submission_check.py scripts/check_ingestion_restart.py scripts/serve.py scripts/launch_submission.py scripts/verify_docker_sandbox_runtime.py scripts/setup_admin.py
.venv\Scripts\mypy.exe app

# 3. Frontend lint, TypeScript check & production Vite build
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build

# 4. Playwright Chromium E2E acceptance (SQLite + PostgreSQL pgvector)
.venv\Scripts\python.exe -u -m scripts.submission_check
.venv\Scripts\python.exe -u -m scripts.submission_check --postgres

# 5. Docker sandbox runtime verification & restart recovery check
.venv\Scripts\python.exe -m scripts.verify_docker_sandbox_runtime
.venv\Scripts\python.exe -u -m scripts.check_ingestion_restart
```

Additional saved evaluation reports live under `eval/reports/`:
- Held-out routing challenge: `35/35` (`1.0000` accuracy, Macro F1 `1.0000`) — [held_out_routing_report.md](eval/reports/held_out_routing_report.md).
- Live `qwen3.5:4b` OCR benchmark across 4 industrial fixtures: `0.0442` Micro CER, `0.0791` Macro CER (`0.0000` CER on `table_pump_telemetry.png`; ambiguous serial tags require human confirmation) — [quantitative_eval_report.md](eval/reports/quantitative_eval_report.md) / [live_e2e_quantitative.md](eval/reports/live_e2e_quantitative.md).

---

## Known Limitations

1. **Academic / Synthetic Readiness Only:** Verified for local demonstrations and controlled synthetic-data testing; **not certified for confidential industrial production use**.
2. **Host-Level Network Egress:** Docker `code_sandbox` runs with `network_mode=none`, and `OllamaProvider` validates loopback/local hostnames, but `STRICT_OFFLINE` does not enforce an OS-wide firewall and Ollama startup can check for updates unless blocked at host/firewall level.
3. **Symlink Test on Windows:** One symlink escape test in `tests/test_tools/test_adversarial_security.py` skips on unprivileged Windows shells that disallow symlink creation.
4. **Citation Verification Limits:** Deterministic checks verify filenames, page tags, numeric values, and lexical overlap—not full semantic entailment. Flagged investigation claims (`RETRIEVAL GUARD: REVIEW SOURCES`) require human review.
5. **Multi-Worker Database Recovery & Tenant Boundaries:** Interrupted-upload startup recovery is validated on single-process SQLite; distributed PostgreSQL worker recovery and exhaustive cross-workspace permission matrices require further production validation.

---

## License

Released under the [MIT License](LICENSE).
