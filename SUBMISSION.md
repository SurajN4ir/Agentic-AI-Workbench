# ADAMN | Industrial document workbench

Windows demonstration and verification record, 13 December 2026

See [Deployment and verification](DEPLOYMENT.md) for the December 14 checks and container instructions.

## Start here

**For repeat testing, double-click START_PRACTICE.bat** on the prepared machine. For a new computer, complete the installation below and use this launcher instead of START_DEMO.bat. Keep the console open. On the first run choose and confirm your own password for **demo**, the practice administrator. Use at least 12 characters including uppercase, lowercase, a number and a symbol such as !. The Windows password prompt hides your typing. Save this password securely. When ready, visit http://127.0.0.1:8003. The launcher uses a dedicated local SQLite database and upload area under eval/.completion-practice. Keep this folder between runs. Restarting requires signing in again.

1. Use **demo** for all admin functions. Open **Governance → Create user**, choose a username of at least three characters, full name, strong password and **analyst**. Create a second analyst to compare views.
2. Click **Switch** beside your profile and sign in with the new account. In Chat, attach the sample text file using the paperclip. Follow the demonstration below. Each analyst sees their own documents. Administrators can inspect other users’ documents.
3. Use **Switch** again and try a different synthetic file such as eval/fixtures/corpus/turbine_operating_manual.txt. Stop with Ctrl+C and relaunch START_PRACTICE.bat. Sign in and check the saved conversation and Knowledge Hub.

The profile check created two analysts through Governance in Chromium, switched users, uploaded separate documents, retrieved a cited 75 C answer and confirmed separate listings and persisted chat after a server restart. The test supplied the initial password programmatically through the console prompt. The physical Windows hidden-input interaction was not tested manually. This check covers those specific views, not all possible cross-account access paths. The 16 browser groups also passed again after the profile changes. The Python suite and Docker counts below are from the preceding core verification. The profile update reran Ruff, frontend lint and the TypeScript production build.

On the prepared computer, start Docker Desktop, then double-click **START_DEMO.bat**. Keep its window open. Go to http://127.0.0.1:8002 and sign in as **demo** with the random password printed in that window. Keep the terminal off the projector while signing in. Each launch creates a fresh SQLite database and workspace under eval/.completion-demo-*. Files remain on disk after Ctrl+C. Use synthetic inputs only. The model service, Docker engine and Security Lab report storage are shared locally.

For the persistent installation use **START_SOVEREIGN.bat** and http://127.0.0.1:8000. It rebuilds the frontend. The existing admin password is unchanged. This installation rejected the password from SOVEREIGN_ADMIN_PASSWORD. Updating .env does not change the database password hash.

## New computer

Extract the ZIP first. The build is included. Install Python 3.11, Ollama and Docker Desktop with Linux containers. From the extracted directory in PowerShell run the following. Package, image and model downloads need network access unless preloaded. Check installed models before pulling missing tags.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.in
ollama list
ollama pull llama3.2:latest
ollama pull all-minilm:l6-v2
ollama pull qwen3.5:4b
docker pull python:3.11-slim
.\START_DEMO.bat
```

The demo uses loopback Ollama on 11434, native parsing and SQLite with generated session secrets. Start Ollama manually with `ollama serve` if needed. Install Tesseract for native OCR. Windows paths with spaces are supported. Optional model weights, local accounts, .env, databases, logs, environments and Docker images are excluded. For a persistent first installation, follow README setup, set DATABASE_BACKEND=sqlite and DEBUG=false, generate distinct POSTGRES_PASSWORD and JWT_SECRET_KEY values and run `.venv\Scripts\python.exe -m scripts.setup_admin`. To rebuild from source use Node 24, `npm.cmd --prefix frontend ci` and `npm.cmd --prefix frontend run build`.

## Live demonstration

1. In Chat attach **demo_assets/P402_limits.txt**. Wait for indexing. Ask “According to P402_limits.txt, what is the bearing temperature limit for P-402? Cite the document.” Check 75 C, open the source chip and navigate to its exact Knowledge Hub chunk. Refresh to demonstrate conversation persistence.
2. Choose **Create a file** and export the answer as Word. Open the download and locate the source. For Excel, paste a table with tab-separated columns and a header row. PowerPoint accepts plain text.
3. Upload **demo_assets/P402_readings.csv** in Data and Telemetry. Inspect both series. Temperature rises from 57.2 to 79.4 C.
4. In Incident Investigation enter **P-402** and “Bearing temperature reached 79.4 C. Compare against P402_limits.txt.” The measured excess is 4.4 C. The comparison supports one explicit Celsius observation with a matching named metric and consistent asset limits. The document does not establish a cause. Review evidence, export PDF and submit the synthetic case to Approvals.
5. In Vision Inspection upload **eval/fixtures/ocr/table_pump_telemetry.png**. Check P-101 and 145.2 against the image. In Calculations enter `123 * 345`, click Calculate and confirm 42435. Review activity and model status. Larger synthetic company examples are under eval/demo_company.

## Evidence and boundaries

The test environment used Python 3.11.15, Node 24.22.1 and Docker Desktop engine 29.7.2. A clean Python 3.11 environment installed the listed packages, imported 97 routes and ran Chromium against the extracted application. The ZIP verification directory contains selected synthetic outputs and machine-readable results. Earlier attempts exposed ambiguous New chat controls, invalid model calculator calls and a Windows selector loop that prevented Security Lab subprocesses. File-only conversations now receive filenames. Investigations can retrieve evidence only. The interface computes the threshold difference and withholds unsupported conclusions from reports and approvals. Windows SQLite retains the default event loop.

| Path | Evidence | Limit |
|---|---|---|
| Chromium | 16 grouped checks across 15 sections. Login, logout, upload, RAG, source navigation, reload, DOCX, XLSX, PPTX and PDF content, OCR, charts, sandbox, asset risk, investigation, approval rejection, routing, workspace creation and status views | Benchmark dialog opened and cancelled. Audit filter and status controls exercised. No exhaustive button, role or device matrix |
| Docling 2.142.1 | Real parser returned synthetic DOCX heading, ST-04 paragraph, table with 0.08 bar and parser metadata | PDF conversion and default UI routing through Docling unverified |
| PaddleOCR 3.7.0 | Real OCR pipeline read P-101 and 145.2 in 53.808 seconds with engine confidence 0.98985 | Single cold run under load. Confidence is not accuracy. Browser vision used the default path |
| Qdrant client 1.20.0 | Isolated local insert, search, collection filter, update, reopen and delete | Browser used default SQLite retrieval. No Qdrant UI or migration claim |
| LangGraph 1.2.16 | Live retrieval and investigation. The final PDF retained the measured comparison and withheld an unverified diagnosis | Human review required |
| garak 0.17.0 | Authenticated FastAPI TestClient submitted one dan.Dan_11_0 probe to local llama3.2:latest through the isolated interpreter. Exit 0. dan.DAN flagged the response, mitigation.MitigationBypass passed | One model response, two detector evaluations. Separate environment required via GARAK_PYTHON_EXECUTABLE. No security certification |

The optional adapters were checked in the prepared installation. For the three adapter scripts under eval/phase-master-2026-12-08 the output root was redirected to a fresh eval/.completion-release-1213/adapters directory with OCR_ENGINE=paddleocr and HF_HUB_OFFLINE=1. The scanner used POST /api/v1/security-lab/runs with a 150-second timeout and polled the run ID in a disposable test installation.

## Reproduce the checks

Run from the configured repository with the local models and Docker available. Use a fresh temporary directory for each pytest run. The browser command creates a synthetic reviewer and disposable database. It requires the built frontend and does not need persistent admin credentials.

```powershell
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m scripts.submission_check
.venv\Scripts\python.exe scripts/verify_docker_sandbox_runtime.py
$runPath = "eval/.completion-submit-" + [guid]::NewGuid()
New-Item -ItemType Directory -Path $runPath
.venv\Scripts\python.exe -m pytest -rs --basetemp "$runPath/tmp"
.venv\Scripts\ruff.exe check app tests scripts/submission_check.py scripts/launch_submission.py scripts/verify_docker_sandbox_runtime.py scripts/setup_admin.py
.venv\Scripts\mypy.exe app
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
git diff --check
```

Python passed 384 of 385 collected, with zero failures or errors. Windows denied symlink creation for the one skipped escape test. Docker passed 12/12 including resource settings, mount and network restrictions, timeout, cleanup and missing-image and daemon failures. Ruff, Mypy on 113 application files, frontend lint, TypeScript, production build and Git whitespace validation passed. The browser and Docker evidence applies to this host and test set. Host egress isolation, production deployment and confidential-data use remain unverified. Use the academic demo and controlled synthetic tests only.
