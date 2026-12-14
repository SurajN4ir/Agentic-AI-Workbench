# Sovereign Workbench Architecture Specification

## 1. Executive Summary

The **Sovereign On-Premise Agentic AI Workbench** is a local-first academic prototype. Local service configuration does not establish host or application-wide network isolation, and the repository does not claim an air gap or guarantee zero data egress.

### Core Architectural Axioms
1. **Local service configuration:** Model and database endpoints can be configured for local services. Host firewall and deployment egress controls must be enforced and independently verified.
2. **Configured fail-closed sandbox:** The code configures capability-dropped, unnetworked containers and a fail-closed path. Runtime enforcement depends on the Docker daemon and must be verified in the target environment; this repository's current report does not establish runtime isolation.
3. **Deterministic Memory Safety & AST Math:** Symbolic mathematics and numerical computations bypass Python `eval()` / `exec()` entirely, utilizing an AST-based SymPy solver.
4. **Layout-Aware Knowledge Processing:** Document ingestion preserves complex table boundaries, headings, and sheet structures across PDF, DOCX, XLSX, and TXT files, linking vector embeddings to explicit page/row citations.
5. **Bounded Agent Execution:** The autonomous ReAct loop is bounded by hard iteration ceilings (default 8, maximum 15) to prevent infinite loops, hallucinated recursions, or resource exhaustion.

---

## 2. System Architecture

```mermaid
flowchart TD
    User([Enterprise User / Browser])
    
    subgraph Frontend_Nginx ["Frontend Presentation Layer (Port 3000)"]
        UI["React 19 + TypeScript Dashboard"]
        Nginx["Nginx Reverse Proxy & Static Host"]
        UI -->|SPA Assets| Nginx
    end

    subgraph Backend_App ["Sovereign Monolith Core (FastAPI - Port 8000)"]
        AuthMid["Security Middleware (no app-wide egress guard)"]
        Router["3-Stage Waterfall Task Router"]
        LangGraph["Bounded LangGraph ReAct Agent"]
        ToolReg["RBAC Gated Tool Registry"]
        DocIngest["Layout-Aware Ingestion & OCR"]
        DocGen["Deliverable File Generator"]
        AuditLog["Append-Only Audit Service"]
    end

    subgraph Local_Storage ["Local Persistence Layer"]
        PG[("PostgreSQL 16 + pgvector")]
        Workspaces[("Host Session Workspaces")]
    end

    subgraph Sandbox_Layer ["Container Isolation Layer"]
        DockerBox["Configured Docker Sandbox\n(network: none, cap_drop: ALL, 512MB RAM; runtime unverified)"]
    end

    subgraph Local_Inference ["Local Model Backend (Port 11434)"]
        Ollama["Ollama Local Inference Service\n(Qwen 2.5 3B / Nomic Embed)"]
    end

    User <-->|HTTPS / WSS / SSE| Nginx
    Nginx <-->|Reverse Proxy /api /health| AuthMid
    AuthMid --> Router
    Router --> LangGraph
    LangGraph --> ToolReg
    LangGraph <--> Ollama
    DocIngest <--> PG
    DocIngest <--> Ollama
    ToolReg --> DockerBox
    ToolReg --> DocGen
    ToolReg --> PG
    DocGen --> Workspaces
    AuthMid --> AuditLog
    AuditLog --> PG
```

---

## 3. Subsystem Breakdown

### 3.1. Identity, Authentication & RBAC
- **Password Hashing:** Bcrypt with 12 computational rounds, maintaining PBKDF2 backwards compatibility. Constant-time dummy verification is executed on unknown usernames to prevent timing attacks.
- **Two-Factor Authentication (2FA):** Time-based One-Time Passwords (RFC 6238 TOTP) using base32 secrets and QR-code pairing.
- **Session Tokens:** Stateless cryptographically signed JWTs (HS256) strictly transmitted via `Authorization: Bearer <token>` HTTP headers. Tokens in query strings are rejected to prevent log leakage.
- **Role-Based Access Control (RBAC):**
  - `admin`: User administration, global audit inspection, system configuration.
  - `developer`: Code execution sandbox, symbolic math, document retrieval, file generation.
  - `analyst`: Symbolic math, document retrieval, deliverable generation.
  - `operator`: Document retrieval, deliverable generation.
  - `viewer`: Read-only queries.

### 3.2. 3-Stage Waterfall Task Router
Incoming prompts are routed through a 4-tier decision cascade in <15ms:
1. **Stage 0 (Manual Override):** Explicit user persona or model selection.
2. **Stage 0.5 (Multimodal Classifier):** Base64/image input detection -> routes to `vision` (`qwen2.5-vl:3b`).
3. **Stage 1 (Extension Analysis):** File extension inspection (`.py`, `.ts`, `.sh` -> `coding`; `.xlsx`, `.csv` -> `coding`).
4. **Stage 2 (Keyword Boundary Inspection):** 40+ regex word boundaries (`def `, `import `, `integral`, `solve`, `eigenvalue`, `plot`) -> `coding` or `math`.
5. **Stage 3 (In-Memory Logistic Classifier):** Scikit-learn TF-IDF + Logistic Regression fitted at startup (~15ms) on synthetic domain vectors. **Zero `.pkl` files stored on disk** to prevent deserialization vulnerabilities.

### 3.3. Local Inference Engine
- Uses `OllamaProvider` connecting via loopback socket to local Ollama daemon.
- Performs runtime extraction and separation of `<think>` reasoning traces from the final response stream.
- Computes dense vector embeddings locally using `nomic-embed-text` (768 dimensions).

### 3.4. Layout-Aware Knowledge Ingestion & RAG
- **Parsers:**
  - `pypdfium2`: High-speed PDF rendering and text layer extraction.
  - `python-docx`: Heading hierarchy, body paragraphs, and structured table grid parsing.
  - `openpyxl`: Multi-sheet cell reading, headers, and formula preservation.
  - `TesseractOCREngine`: Pluggable fallback OCR for scanned PDFs and embedded document images.
- **Chunking Engine:** Layout-aware recursive chunker preserving tables as atomic Markdown tables with inherited section breadcrumbs (`Document > Section > Subsection`).
- **Vector Search:** Async PostgreSQL `pgvector` index using cosine similarity distance (`<=>`). Every result returns explicit provenance citations: `[Source: filename | Page X]`.

### 3.5. Bounded LangGraph Agent Loop
```mermaid
stateDiagram-v2
    [*] --> route_node
    route_node --> reason_node
    reason_node --> should_continue
    
    state should_continue <<choice>>
    should_continue --> tool_node : Has Tool Calls (Iterations < 8)
    should_continue --> synthesize_node : No Tools / Max Iterations Reached
    
    tool_node --> reason_node : Tool Outputs Appended
    synthesize_node --> [*]
```
- Built on LangGraph `StateGraph(WorkbenchState)`.
- Enforces an execution boundary (`max_iterations = 8`, hard max 15).
- If the model loops or attempts redundant tool dispatches beyond the bound, the graph transitions directly to `synthesize_node` with status `max_iterations_reached`.

### 3.6. Configured Docker Sandbox & Math Evaluator
- **Docker Sandbox configuration:** Intended to run inside `python:3.11-slim` with the following settings (runtime enforcement is deployment-dependent and was not verified in this pass):
  - `network_mode = "none"` (hardware/kernel network stack detached)
  - `cap_drop = ["ALL"]` (all root capabilities revoked)
  - `pids_limit = 50` (fork-bomb mitigation)
  - `mem_limit = "512m"` (OOM guardrail)
  - Non-root user execution (`uid:gid = 1000:1000`)
  - Fail-closed: Never falls back to host execution if Docker is offline.
- **SymPy Math Evaluator:** Evaluates equations, limits, derivatives, and matrix operations using SymPy abstract syntax trees without invoking Python `eval()`.

### 3.7. Deliverable File Generator (`doc_gen`)
Autonomous artifact generation creating executive-ready files:
- **Word (.docx):** Corporate heading styles, clean tables with alternate row tinting, bold headers, and page margins.
- **Excel (.xlsx):** Auto-adjusted column widths, formatted numeric headers, grid styling.
- **Markdown (.md):** Clean structural summaries.
All generated files are strictly validated against session workspace boundaries using `validate_workspace_path()`.

---

## 4. Hardware Optimization (AMD Ryzen AI + Radeon 860M)

The platform is explicitly tuned for developer workstations and edge industrial nodes with **24 GB RAM** and integrated **AMD Radeon 860M (RDNA 3.5)**:
- **Default Models:** 3B 4-bit quantized parameters (`qwen2.5:3b`, `qwen2.5-coder:3b`, `qwen2.5-vl:3b`).
- **VRAM Footprint:** ~2.1 GB to 2.4 GB per model instance.
- **Host RAM Budget:**
  - OS + Desktop: ~4.0 GB
  - PostgreSQL + pgvector: ~1.0 GB
  - Ollama runtime + model: ~5.0 GB
  - Sovereign Workbench Monolith: ~1.5 GB
  - Sandbox container (when active): ~0.5 GB
  - Available system headroom: >11.0 GB
- **Inference Mode:** Supports standard CPU inference out-of-the-box; supports AMD ROCm/HIP acceleration via container device mapping (`/dev/kfd`, `/dev/dri`).


## 5. ADAMN additions (2026-12-09, branch feat/adamn-master-build)

- **Dashboard aggregate** pp/dashboard/router.py — GET /api/v1/dashboard/summary:
  owner-scoped DB counts (documents/chunks/collections/assets/sessions/
  investigations/pending approvals), Ollama /api/tags+/api/ps, GPU via
  lifecycle probe (nvidia-smi), CPU/RAM via psutil, Docker daemon probe.
  Every value carries its source; no fabricated metrics.
- **Analytics** pp/analytics/ — pandas profiling endpoint
  POST /api/v1/analytics/profile (CSV/XLSX): missing%, descriptive stats,
  IQR + |z|>3 anomaly counts, least-squares trend per numeric column,
  Pearson correlations. Deterministic; no LLM.
- **Assets/telemetry** pp/assets/models.py:AssetTelemetry — timestamped
  readings (manual|synthetic_demo), POST/GET .../telemetry,
  GET .../risk (documented rule thresholds + trends + human-review
  recommendations; explicitly not a trained ML model), POST /seed-demo
  idempotent synthetic fleet. Asset CRUD is owner-scoped (admin sees all).
- **Investigations** pp/investigations/ — persisted investigation records
  (symptom, evidence, verbatim agent analysis, citation status, reviewer
  status), GET .../export.md report export.
- **Vision history** pp/knowledge/models.py:VisionInspection — every
  /vision-inspect run persisted; GET /vision-inspections owner-scoped.
- **Model operations** pp/models/router.py — GET /models/status,
  admin POST /models/load|unload (unload refuses while inference active).
- **Admin users** pp/identity/admin_router.py — GET/POST /auth/users,
  PATCH /auth/users/{id}/active; self-deactivation blocked; audited.
- **Frontend** — Governance & Access tab (sovereignty posture + users),
  TOTP verification step in login flow, live dashboard telemetry,
  backend analytics panel, asset seed/risk, investigation persistence +
  export, vision history, model VRAM/unload.

Schema note: new tables are auto-created by init_db() on SQLite;
PostgreSQL production requires an Alembic migration (backlog).
