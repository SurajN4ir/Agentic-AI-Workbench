# ADAMN developer handoff

## Starting point

Use the GitHub branch `codex/workbench-chart-release` in `SurajN4ir/Agentic-AI-Workbench`. The reference for this guide is commit `947cc1c2c5e0ccc701f5e2b5c63d0467723d7a99`. The original development machine also has an older local branch and uncommitted work. The published release branch is the reproducible starting point for another machine.

ADAMN is a local AI workbench for engineers working with manuals, maintenance procedures, inspection images and sensor readings. Its central workflow is to upload a source, extract searchable evidence, ask a question, inspect the cited passage and generate a deliverable. Data analysis complements that workflow with calculated statistics and plots. A human reviews findings before using them for an operational decision.

## First start on another Windows computer

Install Git, Python 3.11, Node.js 24 with npm and Ollama. Install the native Tesseract executable with English language data for primary OCR. Docker Desktop with Linux containers is needed for the PostgreSQL container checks and optional Docker execution. The training profile uses SQLite and disables code execution. Initial installation and model provisioning require package access or preloaded copies.

Run these commands in PowerShell. Use a development branch for your own changes.

```powershell
git clone --branch codex/workbench-chart-release https://github.com/SurajN4ir/Agentic-AI-Workbench.git
Set-Location Agentic-AI-Workbench
git rev-parse HEAD
git switch -c dev/continue-workbench
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.in
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
ollama list
```

Start the Ollama application if the service is unavailable. Alternatively run `ollama serve` in a separate terminal. Check `ollama list` before pulling models already present. The configured roles in `models_config.json` use three model tags.

| Model | Job |
|---|---|
| llama3.2:latest | Reasoning, answer synthesis and the configured coding role |
| all-minilm:l6-v2 | Creates 384-dimensional vectors for retrieval |
| qwen3.5:4b | Visual inspection and model-based OCR |

```powershell
ollama pull llama3.2:latest
ollama pull all-minilm:l6-v2
ollama pull qwen3.5:4b
.\START_TRAINING.bat
```

Keep the launcher window open. Save the three generated passwords from its first launch. Visit http://127.0.0.1:8004 and sign in as `admin`, `analyst` or `user`. In a second terminal run `Invoke-RestMethod http://127.0.0.1:8004/ready` and check that database and Ollama both report ok. This is a connectivity check. The exercise below verifies inference and retrieval. Training supplies its own database and session configuration. The built UI is served by FastAPI, so the training workflow needs no separate frontend server.

| Launcher | Address | State |
|---|---|---|
| START_TRAINING.bat | localhost:8004 | Three accounts, generated passwords on first launch, persistent SQLite under eval/.completion-training |
| START_PRACTICE.bat | localhost:8003 | Persistent practice workspace with a first-run password chosen for demo |
| START_DEMO.bat | localhost:8002 | Fresh workspace and a random demo password each launch |
| Docker Compose pilot | See DEPLOYMENT.md | Nginx frontend, FastAPI, PostgreSQL with pgvector and dedicated Ollama volume |

Accounts, model weights, uploads, vector data, generated reports, secrets, virtual environments and installed Node packages belong to each installation. A clone starts with source and synthetic fixtures. For a real data migration, plan a separate backup and restore with the operator. In particular, migration 0004 refuses to resize populated legacy vectors with a mismatched dimension.

## How a request travels through the application

1. **Sign in.** The React client sends credentials to FastAPI. Identity creates a session and issues tokens. Requests carry the authenticated identity. Tenant and role checks belong on the server, including checks on access to documents, tools and artifacts.
2. **Attach a document.** Chat queues an ingestion job. The selected parser reads the file. A digital document can supply text directly. Images or scanned pages use the configured OCR path. Native parsing and Tesseract are the training defaults. The UI checks the job and document state before reporting that searchable chunks exist.
3. **Index and retrieve.** The knowledge service splits material into chunks and retains source information. Embeddings support semantic lookup alongside textual retrieval. A retrieved chunk links the answer to a specific document passage. Opening that passage is the simplest way to check an answer during a demo.
4. **Run the agent.** The routing layer chooses a model role. LangGraph manages routing, reasoning, tool calls, bounded retries and synthesis. The tool registry checks which operations are available. Citation validation checks the produced answer against evidence. A citation still requires human interpretation, especially for numerical or safety-related claims.
5. **Plot uploaded data.** The authenticated analytics endpoint reads CSV or the first XLSX worksheet using pandas. It computes column profiles and supplies row-aligned preview values. Chat and Data & Telemetry use the same chart component. A single measurement uses its own scale. Comparing measurements uses a normalized scale. The plot supports line, bar, area and pie views. The preview covers up to 1,000 rows and 48 columns and the backend profiles up to 200,000 rows. The current interactive view is held in browser memory.
6. **Create a report.** Export chart report captures the selected plot as a PNG. The backend validates it and builds a Word, Excel, PowerPoint or PDF artifact in a session workspace. The download endpoint checks session access. Excel includes preview data alongside the chart image. Reattach the source or use a downloaded report after a page reload.
7. **Investigate and review.** The investigation view combines observed readings and cited limits. It can generate a report and submit a proposed action for human review. Asset Registry, Approvals, Operations Center, Observability and Governance support the surrounding workflow.

## Where to change things

| Change you need | Start here |
|---|---|
| Navigation, new chat, attachment handling, report dialog | frontend/src/App.tsx |
| Authenticated frontend requests | frontend/src/api/client.ts |
| Upload jobs, extraction, missing chunks or evidence links | app/knowledge/jobs.py, app/knowledge/parsers/, app/knowledge/ocr/, app/knowledge/service.py, app/knowledge/router.py |
| Source navigation | frontend/src/components/CitationInspectorDrawer.tsx and KnowledgeHub.tsx |
| Agent selected the wrong model or tool | models_config.json, app/routing/, app/agent/graph.py, app/tools/registry.py |
| Unsupported answer or citation | app/agent/citation_validator.py and app/agent/service.py |
| Wrong statistic, chart or export | app/analytics/service.py, frontend/src/components/DatasetChart.tsx, TelemetryAnalyzer.tsx, app/artifacts/models.py and generator.py |
| Accounts, saved sessions, approvals and audit events | app/identity/, app/tenancy/, app/sessions/, app/approvals/, app/audit/ |
| Startup, settings, migrations or deployment | scripts/launch_training.py, scripts/serve.py, app/main.py, app/config.py, app/database.py, alembic/versions/, docker-compose.yml and DEPLOYMENT.md |
| Browser regression workflow | scripts/submission_check.py and the synthetic fixtures it explicitly uploads |

LangGraph is the workflow engine. Docling is an optional document parser, PaddleOCR an optional OCR engine, Qdrant an optional vector index and garak an optional Security Lab runtime. Installing the base environment does not provision their optional packages, model directories or services. Consult `eval/reports/open_source_integrations_report.md`, the integration-specific requirements files and the live integration status before enabling one. Keep garak in its compatible isolated environment. The sandbox serves explicit code execution. Chat, retrieval, charts and report creation work in the sandbox-disabled training profile.

## First end-to-end exercise

| Action | Expected evidence |
|---|---|
| In Chat attach demo_assets/P402_limits.txt. Ask “According to this procedure, what is the continuous operating bearing temperature limit for P-402? Cite it.” | Answer gives 75 C. Open the source chip and the exact Knowledge Hub chunk. Read the sentence yourself. |
| Attach demo_assets/P402_readings.csv. Select bearing_temperature_C in the chart. | Seven readings go from 57.2 to 79.4 C. First reading above 75 C is at 15:00. The last reading exceeds the cited limit by 4.4 C. |
| Switch between chart types. Export a Word or PDF chart report, download it and open it. | File opens, shows the source filename and selected chart. For Excel, inspect the preview rows too. |
| In Vision & OCR upload eval/fixtures/ocr/table_pump_telemetry.png. | Compare P-101, 145.2, 320 and 62.4 with the image. Inspect decimals and serial characters individually. |
| In Incident Investigation enter P-402 and the observed 79.4 C. Compare with P402_limits.txt, export the PDF and submit a synthetic approval. | Check that the comparison uses the cited limit and that a reviewer can see the proposed action. Temperature alone cannot establish why the pump heated up. |
| Switch profiles and try the fictional dossier in eval/demo_company. | Ask for NS-P101 maximum discharge pressure and rated flow. Check 145.2 PSI and 320 GPM against its cited source. This dossier describes a different pump. |

## Development loop and verification

After changing React or TypeScript, rebuild the frontend and refresh the browser. After changing Python, stop and restart the relevant launcher. Preserve the profile directory to retain accounts and data. For automated checks use disposable fixtures and test databases. Inspect the environment variables used by tests/conftest.py and supply local test settings where required. Never put deployment passwords into tracked files.

```powershell
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\mypy.exe app
$run = "eval/.completion-handoff-" + [guid]::NewGuid()
New-Item -ItemType Directory -Path $run
.\.venv\Scripts\python.exe -m pytest -rs --basetemp "$run/tmp"
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m scripts.submission_check
```

The browser check uses native Ollama, its configured models and Docker for the sandbox path. Preload python:3.11-slim for that path. With Docker Desktop and pgvector/pgvector:pg16 already present, add `--postgres` to exercise PostgreSQL migrations and the production calculator-only path. Optional checks depend on local binaries, runtime versions and privileges. Record actual pass, skip and failure counts on the new host.

## Where to continue

First reproduce the pump workflow and record the OS, Python, Node, Docker, Ollama and model tags. A working login and healthy service alone do not establish that a particular model or parser can process a document. If a cited answer fails, inspect extraction, then retrieved chunks, then generation. If the chart is wrong, compare the analytics response with the original rows before editing the renderer. If the page looks stale, rebuild frontend/dist and verify the port and launcher.

The last full suite on the development host had 387 passes and one Windows symlink skip before the chart changes. Chart changes subsequently passed eight focused backend tests, the frontend build and lint, and browser checks for CSV, XLSX, chart controls and embedded downloads in four formats. The next developer should run the full suite on this exact release and add a repeatable chart-export browser regression. A next product improvement is storing chart settings and an authorized reference to the source dataset per conversation so the selected view can be restored after refresh.

Academic demos and controlled synthetic-data testing are the established use cases. For a confidential industrial installation, outstanding work includes deployment-specific access-control testing, backup restoration, TLS and secrets management, host network-egress verification, load testing, OCR quality on representative samples and verification of the dedicated Compose Ollama service. The application’s local configuration alone does not certify those controls.
