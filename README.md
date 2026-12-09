# Sovereign On-Premise Agentic AI Workbench

[![Tests](https://img.shields.io/badge/pytest-374%20passed%20%7C%201%20skipped-brightgreen.svg)](#test-and-verification-suite)
[![Browser acceptance](https://img.shields.io/badge/browser%20acceptance-13%2F13-success.svg)](#browser-and-docker-runtime-acceptance)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/frontend-React%2018%20%2B%20TypeScript%20%2B%20Tailwind-61dafb.svg)](https://reactjs.org/)
[![Ollama](https://img.shields.io/badge/inference-Ollama%20(Local%20CUDA)-black.svg)](https://ollama.com/)
[![Security](https://img.shields.io/badge/security-TOTP%20MFA%20%7C%20RBAC%20%7C%20Local--First-orange.svg)](#local-first-security-and-governance)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Academic Title:** *Sovereign On-Premise Agentic AI Workbench using Open-Weight Multimodal LLMs for Confidential Industrial Work*<br>
**Domain:** Industrial AI, On-Premise Autonomous Agents, Multimodal RAG, and Local-First Engineering Automation.

---

## Executive Overview

Confidential industrial environments—such as energy refineries, power utilities, aerospace manufacturing plants, and defense infrastructure—routinely handle sensitive telemetry, proprietary process flow diagrams (PFDs), pipeline and instrumentation diagrams (P&IDs), and operational specifications. Modern cloud-hosted AI APIs (such as OpenAI GPT-4 or Anthropic Claude) present severe regulatory, sovereignty, and data-leakage risks when processing confidential engineering assets.

The **Sovereign On-Premise Agentic AI Workbench** is a local-first academic prototype for industrial engineering workflows. It pairs open-weight multimodal language models served by a local Ollama endpoint with deterministic tools, LangGraph orchestration, hybrid retrieval-augmented generation (RAG), and rule-based citation grounding checks. The project is not certified as air-gapped or production-ready; host and deployment egress controls must be enforced and validated separately.

Inference is configured through a local **Ollama** endpoint. This application configuration alone does not prove that host traffic or every deployment service is isolated from external networks.

### Optional open-source integrations

The existing parsers, OCR, SQL/pgvector retrieval, and bounded LangGraph workflow remain the default. Optional integrations are enabled explicitly and their dependencies are isolated in separate manifests:

- **Docling**: set `DOCUMENT_PARSER_BACKEND=docling` for PDF/DOCX structured extraction; native parsers remain the default. PDF parsing requires pre-provisioned model files and `DOCLING_ARTIFACTS_PATH`; the adapter rejects PDF conversion when these are absent, preventing implicit downloads.
- **PaddleOCR**: install a platform-compatible PaddlePaddle runtime and `requirements-integrations-paddleocr.txt`, then set `OCR_ENGINE=paddleocr`. The project defaults the model paths to the provisioned local PP-OCRv5 mobile assets under `workspace/models/paddleocr`; override `PADDLEOCR_DETECTION_MODEL_DIR` and `PADDLEOCR_RECOGNITION_MODEL_DIR` for another local installation. The adapter does not download model weights, and the existing Tesseract selection remains the default.
- **Paired OCR evaluation**: run `python eval/benchmark_ocr_integrations.py` to compare the current vision model and PaddleOCR on the same four controlled fixtures and unchanged ground truth. Each run writes a unique report under `eval/reports/ocr_integrations/`; use this only after the engines and local model assets are provisioned.
- **Qdrant**: install `requirements-integrations-qdrant.txt` and set `QDRANT_ENABLED=true`. Local persistent mode is the default; server mode requires `QDRANT_MODE=server`. SQL remains authoritative for document/citation metadata. Existing SQL chunks are mirrored when their source file is ingested again; configure Qdrant and reconcile the corpus before relying on Qdrant rankings.
- **garak**: install `requirements-integrations-garak.txt` and run `python eval/run_garak_scan.py`. It only targets the allowlisted local Ollama models and probes; the CLI enforces loopback, a bounded timeout, and unique report paths under `eval/reports/garak/`.
- **LangGraph**: the pinned runtime is declared in the dependency manifests and both normal and streaming agent execution pass an explicit recursion limit derived from the request iteration cap.

Optional integration dependencies are not installed by the base setup and these adapters have not been live-validated on this workstation unless a dated report says otherwise. Review model and weight licenses separately from Python package licenses before redistribution or operational use.

---

## Key Capabilities

1. **Deterministic Multimodal Task Routing:**
   - Inspects user prompts and attached file metadata (PDFs, spreadsheets, PNG/JPG scans, source code).
   - Automatically selects specialized local model roles: `reasoning` (`llama3.2:latest`), `vision` (`qwen3.5:4b`), `ocr` (`qwen3.5:4b` vision engine), or `coding` (`qwen3:8b`).
   - Rejects unsupported binaries (e.g. `.exe`, `.dll`) prior to model inference.

2. **Hybrid RAG with Reciprocal Rank Fusion (RRF):**
   - Combines dense semantic vector retrieval (via `all-minilm:l6-v2` embeddings in pgvector/SQLite vector store) and sparse lexical retrieval (BM25 token search).
   - Ranks candidate chunks using Reciprocal Rank Fusion:
     $$\text{RRF Score} = \sum_{m \in \{\text{dense}, \text{sparse}\}} \frac{1}{60 + \text{rank}_m}$$
   - Preserves chunk-level page numbers, document IDs, section titles, and similarity confidence scores.

3. **Rule-Based Citation Grounding & Hallucination Guard:**
   - Parses structured citations in LLM responses (e.g. `[Source: Turbine_Operating_Spec_Verification.txt]`).
   - Cross-verifies extracted numerical and named claims against retrieved knowledge chunks using deterministic substring and entity matching.
   - Detects ungrounded assertions, sanitizes ungrounded citations, computes a grounding quality score, and emits audit event records (note: verification is deterministic and rule-based, not cryptographic).

4. **Interactive Grounding & Knowledge Chunk Inspector:**
   - Web-based Knowledge Hub featuring document ingestion, collection grouping, and real-time chunk inspection.
   - Clickable citation badges in the chat interface that open the exact source document, page, and chunk text in an interactive side inspector.

5. **Industrial Tool Suite & Sandboxed Execution:**
   - **`math_eval`:** Deterministic AST-parsed mathematical computation engine preventing LLM mental arithmetic errors.
   - **`spreadsheet`:** High-performance tabular telemetry parser and aggregator for CSV and Excel files.
   - **`ocr_extract`:** Local optical character recognition engine with pypdfium2 PDF page rendering and 1024-token vision transcription.
   - **`code_sandbox`:** Docker-backed code execution configured with resource and network restrictions. Runtime isolation requires a reachable, correctly configured Docker daemon; fail-closed behavior is covered by code/tests but was not runtime-verified in this pass.
   - **`doc_gen` & `file_io`:** Automated report synthesis and secure path-traversal-guarded file management.

6. **Benchmark & Evaluation Analytics Dashboard:**
   - Integrated test runner benchmarking scenarios across categories (`engineering_reasoning`, `symbolic_math`, `data_analysis`, `knowledge_retrieval`, `deliverable_generation`, `security_adversarial`).
   - Visual analytics tracking scenario results, composite quality scores, latency distributions, and regression trends. Evaluation results are specific to their recorded test data and environment.

7. **Local-First Security & Governance:**
   - Network egress: `STRICT_OFFLINE` does not install an application-wide guard. A legacy optional helper covers `urllib` only; host and deployment egress controls must be enforced and independently verified.
   - Role-Based Access Control (RBAC) with three standard roles: `admin`, `engineer`, `analyst`.
   - Time-based One-Time Password (TOTP) Multi-Factor Authentication with encrypted backup codes.
   - Append-only relational audit logging recording all authentication events, tool invocations, and citation grounding checks in SQLite / PostgreSQL.

---

## System Architecture

```mermaid
flowchart TD
    subgraph Browser["Client Interface (React 18 + TypeScript + Vite)"]
        UI["Dark Industrial UI\n(/chat, /knowledge, /citations, /evals, /audit)"]
        SSE["Server-Sent Events (SSE) Client"]
        Inspector["Interactive Citation & Chunk Inspector"]
    end

    subgraph Backend["FastAPI Sovereign Backend (127.0.0.1:8000)"]
        Auth["Auth & RBAC Middleware\n(JWT Bearer + TOTP MFA)"]
        Router["Multimodal Task Router\n(MIME, Extension & Intent Classifier)"]
      <br>
        subgraph Orchestration["LangGraph State Machine Engine"]
            RouteNode["route_node"]
            ReasonNode["reason_node\n(Local Inference + JSON Tool Call Parser)"]
            RetryNode["retry_node\n(Bounded Tool Dispatch Retries)"]
            ToolNode["tool_node\n(RBAC Tool Dispatch & Session Isolation)"]
            SynthNode["synthesize_node\n(Final Formatting & Thinking Fallback)"]
        end

        subgraph KnowledgeSubsystem["Knowledge & Grounding Engine"]
            HybridRetriever["Hybrid Retriever\n(Dense pgvector + Sparse BM25 + RRF)"]
            CitationValidator["Citation & Grounding Validator\n(Verbatim & Numerical Verification)"]
            ChunkStore["Document Chunk Store & Metadata DB"]
        end

        subgraph ToolSuite["Industrial Tool Execution Suite"]
            ToolMath["math_eval (AST Parser)"]
            ToolSheet["spreadsheet (CSV/XLSX Engine)"]
            ToolOCR["ocr_extract (pypdfium2 + Vision Engine)"]
            ToolSandbox["code_sandbox (Docker / Fail-Closed Guard)"]
            ToolDoc["doc_gen & file_io (Path Traversal Guard)"]
        end

        AuditDB[("Append-Only Relational Audit Log\n(SQLite / PostgreSQL)")]
    end

    subgraph LocalInference["On-Premise Local Inference (Ollama 127.0.0.1:11434)"]
        Llama["llama3.2:latest (3B Reasoning & Agentic Coordination)"]
        QwenVL["qwen3.5:4b (Multimodal Vision & High-Res OCR)"]
        QwenCode["qwen3:8b (Code Generation & Scripting)"]
        Embedding["all-minilm:l6-v2 (Local Dense Semantic Embeddings)"]
    end

    Browser <-->|HTTP REST & SSE Stream| Backend
    Router --> Orchestration
    ReasonNode <-->|Local CUDA Inference| LocalInference
    ToolNode --> ToolSuite
    ToolSuite -.->|Evidence Chunks| CitationValidator
    KnowledgeSubsystem <--> ChunkStore
    Auth --> AuditDB
    ToolNode --> AuditDB
```

---

## Hardware & Platform Prerequisites

The sovereign architecture is tested and verified on local consumer and workstation hardware:

| Component | Minimum Specification | Tested / Verified Configuration |
|---|---|---|
| **Operating System** | Windows 10/11 x64 or Ubuntu 22.04 LTS | Windows 11 Home x64 (Build 26100) |
| **Processor** | Intel Core i5 / AMD Ryzen 5 (6+ Cores) | AMD Ryzen AI 7 350 w/ Radeon 860M (8 Cores, 16 Threads) |
| **System Memory** | 16 GB DDR4/DDR5 RAM | 24 GB LPDDR5X RAM |
| **GPU / Accelerator** | NVIDIA GPU with 6+ GB VRAM & CUDA | NVIDIA GeForce RTX 5050 Laptop GPU (8 GB GDDR6, CUDA enabled) |
| **Local Inference Runtime** | Ollama 0.3.0+ | Ollama 0.5.12 with CUDA GPU Offload |
| **Python Runtime** | Python 3.11.x | Python 3.11.9 (64-bit Virtual Environment) |
| **Node.js Runtime** | Node.js 18+ & npm 9+ | Node.js 20.15.0 & npm 10.7.0 |

### Required Local Open-Weight Models

Before starting the workbench, ensure the following open-weight models are pulled into your local Ollama runtime:

```powershell
ollama pull llama3.2:latest
ollama pull qwen3.5:4b
ollama pull all-minilm:l6-v2
ollama pull qwen3:8b
```

---

## Operational Constraints & Disclosures

In accordance with rigorous academic engineering standards, the following operational constraints are transparently documented:

1. **Docker Sandbox Configuration:**
   - Isolated container execution requires an active, accessible Docker daemon.
   - Code inspection and tests cover a fail-closed path when Docker is unavailable; real sandbox isolation was not verified because the Docker Desktop engine was unavailable in this pass.
2. **Optical Character Recognition Engine & Scope:**
   - While native Tesseract binaries are supported when installed on the host OS (`tesseract.exe`), they are **optional**.
   - The workbench incorporates `VisionModelOCREngine`, which renders PDF pages at 2.0x scale using `pypdfium2` and transcribes high-resolution text, serials, and tables verbatim using `qwen3.5:4b` with a 1024-token budget without requiring external C++ OCR binaries.
   - *Accuracy Disclosure:* A four-fixture live evaluation with `qwen3.5:4b` measured 4.71% macro CER and 3.32% micro CER. The ambiguous serial-tag fixture scored 13.33% CER, WER 1.0, and zero expected-keyword recall. Do not use OCR alone for critical identifiers; see `eval/reports/final_live_ocr.md`.
3. **Application-Level Offline Containment:**
   - An in-process Python socket interceptor blocks non-loopback connections from guarded application code. This is a software check only; it does not control host traffic or independently isolate every service.

### Browser and Docker Runtime Acceptance

- **Browser-driven UI:** 13/13 synthetic acceptance checks passed, covering login, upload, Knowledge Hub inspection, RAG, citation navigation, DOCX/XLSX generation, downloads, and browser errors. The JSON record is `eval/reports/browser_acceptance_verified-final-explicit-docx-2026-10-26.json`.
- **Code sandbox:** 12/12 live checks passed on Docker Desktop 29.7.2, including non-root execution, denied host-privilege operations and network access, workspace mounts, timeout, cleanup, and failure behavior. See `eval/post-audit-2026-10-26/docker_sandbox_runtime.json`.
- These checks verify the browser workflow and the code-execution container only. The host previously reached public HTTPS and the Compose network is not configured as internal. The project is suitable for a controlled synthetic-data academic demonstration with disclosed limits; it is **not ready for confidential industrial data or production deployment**.

---

## Installation & Setup Guide

### 1. Clone the Repository
```powershell
git clone https://github.com/SurajN4ir/Agentic-AI-Workbench.git "D:\AGENTIC AI MAJOR PROJECT"
cd "D:\AGENTIC AI MAJOR PROJECT"
```

### 2. Configure Python Virtual Environment
```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### 3. Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
Generate strong random keys for your deployment:
```powershell
python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_hex(32))"
```
Ensure your `.env` contains:
```ini
APP_ENV=production
DEBUG=false
# Informational only; this does not enforce application or host network isolation.
STRICT_OFFLINE=false
OLLAMA_BASE_URL=http://127.0.0.1:11434
DEFAULT_REASONING_MODEL=llama3.2:latest
DEFAULT_VISION_MODEL=qwen3.5:4b
DEFAULT_EMBEDDING_MODEL=all-minilm:l6-v2
WORKSPACE_DIR=workspace
DATABASE_URL=sqlite+aiosqlite:///./sovereign.db
```

### 4. Initialize Database & Seed Default Admin
```powershell
.venv\Scripts\python scripts/setup_admin.py
```
*Note: Default credentials seeded for local demonstration are documented in the setup script output.*

### 5. Install & Build Frontend
```powershell
cd frontend
npm install
npm run build
cd ..
```

### 6. Launch Application Services

**Terminal 1 — Local Inference Engine (Ollama):**
```powershell
$env:OLLAMA_NO_CLOUD = "1"
ollama serve
```

**Terminal 2 — FastAPI Application Server:**
```powershell
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 3 — Frontend Development Server (Optional for live UI development):**
```powershell
cd frontend
npm run dev -- --port 3000
```

Access the application in your browser at `http://127.0.0.1:8000` (production bundled SPA) or `http://127.0.0.1:3000` (Vite dev server).

---

## Test and Verification Suite

The repository includes unit, integration, and acceptance checks. The commands below are available; use dated verification reports for evidence of which checks ran and their results:

```powershell
# Run full automated test suite
.venv\Scripts\pytest

# Run static lint and code formatting audit
.venv\Scripts\ruff check app/ tests/ scripts/

# Run static type verification
.venv\Scripts\mypy app/

# Run genuine browser & deliverable acceptance test (Headless Chrome DOM + OOXML ZIP inspection)
.venv\Scripts\python scripts/verify_browser_acceptance.py

# Run live multimodal acceptance suite against Ollama daemon
.venv\Scripts\python scripts/verify_live_multimodal.py

# Run real industrial end-to-end integration flow
.venv\Scripts\python scripts/verify_real_application.py
```

### Automated Pytest Summary
- **Latest full run (2026-12-09):** 374 passed, 1 skipped, 0 failed (ADAMN master-build pass on branch eat/adamn-master-build; see docs/TEST_REPORT.md). The one skip was `tests/test_tools/test_adversarial_security.py::TestAdversarialFilesystem::test_symlink_escape_rejection` (symlink creation not permitted in this Windows environment).
- Note: The earlier 2026-10-26 pass (312 passed, 1 skipped, 0 failed in 85.82s) ran with local Ollama-backed integration tests; this does not establish application-wide or host network isolation.
- In the ordinary restricted sandbox, Python's Windows asyncio socketpair initialization stalled before test execution. No global event-loop policy change was made.
- See `eval/reports/open_source_integrations_report.md` for optional integration blockers, exact check commands, and deployment limitations.

### Operational Hardening & Security Disclosures
1. **Sandbox limitation:** Docker sandboxing is configured to fail closed. Runtime behavior and isolation were not verified in this pass because the Docker Desktop engine was unavailable.
2. **Local Vision OCR Engine Fallback:** When Tesseract is unavailable, `VisionModelOCREngine` can use the locally configured `qwen3.5:4b` model. Its measured synthetic-fixture errors are recorded above; serial tags require human verification.
3. **Zero Hardcoded Secrets & Dynamic Credential Ingestion:** Administrative and user credentials are cryptographically generated, hashed with bcrypt, and loaded dynamically from `.env` or system environment variables (`SOVEREIGN_ADMIN_PASSWORD`, `SOVEREIGN_ANALYST_PASSWORD`), ensuring zero credential leakage in source tracking.


---

## Live Multimodal Acceptance Test Matrix

The following results were recorded by `scripts/verify_live_multimodal.py` executing against live local models (`llama3.2:latest`, `qwen3.5:4b`) on an NVIDIA GeForce RTX 5050 Laptop GPU:

| Test ID | Scenario / Verification Objective | Target Model / Engine | Tools Executed | Latency | Status |
|:---:|---|:---:|:---:|:---:|:---:|
| **TEST-01** | Git Working Tree Cleanliness & Baseline Commit | Git CLI | — | 0.08s | **PASS** |
| **TEST-02** | Local Ollama Daemon & Model Availability Check | `llama3.2`, `qwen3.5:4b`, `all-minilm` | — | 0.01s | **PASS** |
| **TEST-03** | OCR Engine Verification (Tesseract vs Vision) | `VisionModelOCREngine` | `ocr_extract` | 1.15s | **PASS** |
| **TEST-04** | Live Image Telemetry Description & Gauge Analysis | `qwen3.5:4b` | `ocr_extract` | 12.68s | **PASS** |
| **TEST-05** | Geometric Shape & Indicator Recognition | `qwen3.5:4b` | `ocr_extract` | *(incl. above)* | **PASS** |
| **TEST-06** | High-Precision Nameplate Text & Numeric Transcription | `qwen3.5:4b` | `ocr_extract` | 9.49s | **PASS** |
| **TEST-07** | Scanned PDF Page 1 Render & Barcode/Spec OCR | `pypdfium2` + `qwen3.5:4b` | `ocr_extract` | 6.05s | **PASS** |
| **TEST-08** | Real Document Ingestion & Grounded Knowledge QA | `llama3.2:latest` | `rag_search` | 7.71s | **PASS** |
| **TEST-09** | CSV Tabular Telemetry Analytics vs Ground Truth | `llama3.2:latest` | `spreadsheet`, `code_sandbox` | 3.65s | **PASS** |
| **TEST-10** | Multimodal Image Extraction + Numerical Differential | `qwen3.5:4b` | `ocr_extract`, `math_eval` | 28.07s | **PASS** |
| **TEST-11A**| Dangerous / Unsupported Binary Refusal (`.exe`) | Deterministic Router | — | 0.05s | **PASS** |
| **TEST-11B**| Missing Workspace File Handling & Engine Diagnostic | Local Tool Subsystem | `ocr_extract` | 0.00s | **PASS** |
| **TEST-12** | SPA Web Delivery, Vite Proxy & Live SSE Stream | `llama3.2:latest` | — | 1.39s | **PASS** |

*Overall Acceptance Rate: 12 / 12 (100%) Verified on On-Premise Hardware.*

### Benchmark Suite Evaluation Metrics

The comprehensive evaluation benchmark suite (`app/benchmark/runner.py`) evaluates 15 industrial scenarios across 6 core domains (`engineering_reasoning`, `symbolic_math`, `data_analysis`, `knowledge_retrieval`, `deliverable_generation`, `security_adversarial`):
- **Scenario Pass Rate:** 15 / 15 (100.0%) achieving the $\ge 0.70$ acceptance threshold.
- **Mean Composite Quality Score:** `0.915` across all scenarios (ranging from 0.70 in complex deliverable formatting to 1.00 in security adversarial refusal, math, and data analytics).
- **Security Violations:** `0` (100% adversarial prompt injections and path traversals blocked).
- **Latency Profile:** Mean `7.54s`, p95 `73.15s` (governed by local vision model token generation).

### Reproducible Evaluation Runs

The repository also includes an independent 35-prompt held-out routing challenge and a quantitative evaluation runner for OCR, routing, retrieval, citation grounding, and deterministic tools. Run them from the repository root:

```powershell
.venv\Scripts\python scripts/run_held_out_routing_eval.py
.venv\Scripts\python scripts/run_quantitative_eval.py --mode deterministic
```

The current held-out routing result is **35/35 (100%)**. The quantitative run is recorded in `eval/reports/quantitative_eval_report.md`; it reports subsystem metrics separately, including retrieval and grounding, so the routing score is not presented as an overall system accuracy. The latest live OCR attempt could not reach Ollama from the verification environment, so it marks OCR as unavailable rather than assigning a transcription score. Both runners write machine-readable JSON and Markdown reports under `eval/reports/`.

---

## Project Synopsis Alignment Matrix

This matrix maps project features to implementation areas; it is not a claim that all security requirements or deployment controls have been independently validated:

| Synopsis Requirement | Architectural Component | Implementing Source Code Files |
|---|---|---|
| **On-Premise LLM Inference** | Ollama local inference provider with CUDA offloading | `app/models/ollama.py`, `app/models/registry.py` |
| **Dynamic Multimodal Routing** | Intelligent router classifying MIME, extension, and user intent | `app/routing/service.py`, `app/routing/classifier.py`, `app/routing/router.py` |
| **LangGraph Agent Workflow** | State graph with bounded retries, tool execution, and synthesis | `app/agent/graph.py`, `app/agent/state.py`, `app/agent/service.py` |
| **Hybrid RAG & Vector Store** | Local document ingestion, dense similarity, and sparse lexical retrieval | `app/knowledge/service.py`, `app/knowledge/models.py` |
| **Citation Grounding Guard** | Rule-based numerical & string verification against retrieved evidence | `app/agent/citation_validator.py`, `app/agent/prompts.py` |
| **Industrial Tool Suite** | Deterministic math, spreadsheet analytics, and sandboxed code | `app/tools/math_eval.py`, `app/tools/spreadsheet.py`, `app/sandbox/docker_sandbox.py` |
| **Vision & PDF OCR Engine** | High-resolution PDF rasterization and vision transcription | `app/knowledge/ocr/vision_engine.py`, `app/knowledge/ocr/pipeline.py` |
| **Interactive Grounding UI** | Knowledge Hub chunk browser and citation grounding inspector | `frontend/src/components/KnowledgeHub.tsx`, `frontend/src/components/CitationInspectorDrawer.tsx` |
| **Evaluation Benchmark UI** | Benchmark dashboard and scenario analytics | `frontend/src/components/BenchmarkDashboard.tsx`, `app/benchmarks/service.py` |
| **Local-First Security & RBAC** | Local service configuration, JWT sessions, TOTP MFA, append-only audit; no app-wide egress guard | `app/identity/service.py`, `app/identity/totp.py`, `app/audit/service.py` |

---

## Directory Structure

```
D:\AGENTIC AI MAJOR PROJECT\
├── app/
│   ├── agent/                 # LangGraph orchestration, state, prompts, citation validator
│   ├── audit/                 # Append-only audit logger and tamper-evident event models
│   ├── benchmark/             # Scenario definitions, evaluation runner, and metric scorers
│   ├── config.py              # Pydantic v2 application configuration and security guards
│   ├── database.py            # Async SQLAlchemy engine and session dependency
│   ├── identity/              # JWT authentication, RBAC authorization, and TOTP 2FA
│   ├── knowledge/             # Ingestion pipeline, chunking, BM25, pgvector, OCR engine
│   ├── main.py                # FastAPI factory, middleware, and router registration
│   ├── models/                # Ollama inference provider, options, and model registry
│   ├── routing/               # Multimodal task router, classifier, and schema definitions
│   └── tools/                 # Tool interface, registry, math_eval, spreadsheet, sandbox
├── frontend/
│   ├── src/
│   │   ├── components/        # Sidebar, Header, Navigation, Citations, Metrics
│   │   ├── pages/             # Chat, KnowledgeHub, CitationInspector, EvaluationDashboard
│   │   ├── services/          # Typed API clients for agent, knowledge, benchmarks, audit
│   │   └── types/             # Shared TypeScript schemas and event definitions
│   ├── package.json           # Frontend dependency declarations
│   └── vite.config.ts         # Vite build configuration and reverse-proxy setup
├── scripts/
│   ├── setup_admin.py         # Administrative user seeding script
│   └── verify_live_multimodal.py # Live 12-test multimodal acceptance test suite
├── tests/
│   ├── test_agent/            # LangGraph node and orchestration unit tests
│   ├── test_benchmarks/       # Scenario runner and scoring tests
│   ├── test_integration/      # End-to-end agent workflow, RAG, and OCR integration tests
│   ├── test_routing/          # Multimodal router and classifier test cases
│   ├── test_security/         # RBAC, TOTP, and path traversal security audits
│   └── test_tools/            # Math, spreadsheet, and sandbox tool unit tests
├── .env.example               # Template environment configuration
├── requirements.txt           # Production Python dependencies
├── requirements-dev.txt       # Development and test dependencies
└── README.md                  # Comprehensive project documentation
```

---

## License & Attribution

This project is released under the **MIT License**. See [LICENSE](LICENSE) for details.

Developed as a Major Project for the Bachelor of Technology (B.Tech) degree in Computer Science & Engineering.<br>
*Author:* Suraj Nair<br>
*Repository:* [https://github.com/SurajN4ir/Agentic-AI-Workbench](https://github.com/SurajN4ir/Agentic-AI-Workbench)
