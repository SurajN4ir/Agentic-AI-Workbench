# ADAMN release candidate | 14 December 2026

Use synthetic data on a controlled workstation. Keep all old local images and build caches private. An earlier local backend build included the evaluation workspace. Only use a fresh build from this package. The corrected backend uses explicit file selection and runs as UID 1000.

## Local practice

For installation see SUBMISSION.md. On the prepared Windows machine, stop the old launcher with Ctrl+C before starting the same profile again. Run START_PRACTICE.bat, keep the console open and sign in at http://127.0.0.1:8003 as demo with your chosen practice password. START_DEMO.bat starts an independent, empty session on port 8002 and prints a random password. Do not share the console. Local demo and practice modes are for synthetic inputs.

1. Attach demo_assets/P402_limits.txt to Chat. Wait for indexing, ask for the bearing temperature limit for P-402 and confirm 75 C against the source chip and Knowledge Hub chunk.
2. Export the answer to Word. Load demo_assets/P402_readings.csv into telemetry and compare the plotted readings with the CSV.
3. Open Vision Inspection and upload eval/fixtures/ocr/table_pump_telemetry.png. Check the first row against the original, especially 145.2. Inspect every OCR value before use. Try 123*345 in Calculations and check 42435.

## Fresh Docker pilot

Use an unused project name, new volumes and a free frontend port. Never point this procedure at an existing database. Migration 0004 rejects legacy populated embeddings of the wrong dimension. Back up existing data and test re-indexing separately. No migration of a populated installation was validated.

In a new PowerShell window in the extracted directory, generate independent secrets and store them in a protected secret manager for future launches. Keep them out of source control and logs. Reuse those values for subsequent launches. Check available memory and storage before downloading missing models. The three local model files total approximately 5.5 GB. The Ollama container has its own model volume and may run on CPU.

```powershell
$env:COMPOSE_PROJECT_NAME = "adamn_pilot"
$env:FRONTEND_PORT = "3010"
$env:CORS_ALLOWED_ORIGINS = "http://127.0.0.1:3010"
$env:POSTGRES_PASSWORD = py -3.11 -c "import secrets; print(secrets.token_hex(32))"
$env:JWT_SECRET_KEY = py -3.11 -c "import secrets; print(secrets.token_hex(48))"
docker compose config --quiet
docker compose build backend frontend
docker compose up -d postgres ollama
docker compose exec ollama ollama list
# Pull only missing models during approved provisioning.
docker compose exec ollama ollama pull llama3.2:latest
docker compose exec ollama ollama pull all-minilm:l6-v2
docker compose exec ollama ollama pull qwen3.5:4b
docker compose up -d --wait backend frontend
docker compose ps
Invoke-RestMethod http://127.0.0.1:3010/ready
docker compose exec backend python -m scripts.setup_admin
```

Confirm database and ollama both report ok. Create the administrator only on first setup. Visit http://127.0.0.1:3010 and repeat the sample workflow. Stop with `docker compose stop`. Only Nginx publishes a loopback port. No Docker socket is mounted. Code execution is disabled. The calculator remains available.

## Evidence and limits

The Windows browser checks used local Ollama and Playwright Chromium with separate SQLite and fresh Docker pgvector databases. The Linux image check used Nginx, FastAPI and pgvector containers with Docker Desktop's host.docker.internal:11434 for the installed Ollama models. This differs from the Compose pilot's dedicated Ollama container. The latter and its model provisioning remain untested. Database readiness alone does not establish model availability.

The initial container check passed 15 of 16 groups. Tesseract read 145.2 as 1452. Thin-grid removal and upscaling restored the three rows on the same synthetic image. The final engine returned a mean word confidence of 0.93 on that table. The ambiguous serial tag scored 0.53 and still had transcription errors. These are engine scores, not accuracy measurements. No ground truth was changed.

Browser checks cover selected paths. The evaluations check opens and cancels a dialog. Security and integrations checks refresh status. These do not demonstrate a completed security scan or every optional integration. Prior to any confidential deployment require independently tested authorization boundaries, TLS, secret rotation, backup restoration, host firewall and egress policies, dependency and image review, resource limits and concurrency testing. STRICT_OFFLINE alone cannot enforce network isolation.

### Reproduction

Use a prepared environment with dependencies, Chromium, the listed local models and cached Docker images python:3.11-slim and pgvector/pgvector:pg16. Use a new temporary directory for each suite run.

```powershell
$run = "eval/.completion-" + [guid]::NewGuid()
New-Item -ItemType Directory -Path $run
.venv\Scripts\python.exe -m pytest -rs --basetemp "$run/tmp"
.venv\Scripts\ruff.exe check app tests scripts/submission_check.py scripts/serve.py scripts/launch_submission.py alembic/versions/0004_complete_postgres.py
.venv\Scripts\mypy.exe app
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
.venv\Scripts\python.exe -m scripts.submission_check
.venv\Scripts\python.exe -m scripts.submission_check --postgres
git diff --check
```

## Final results

387 passed, 1 Windows symlink test skipped, 0 failed, 0 errors in 193.86 seconds. Mypy checked 113 application files. Ruff, frontend lint, TypeScript and Vite, Docker builds, Compose validation and Git whitespace checks passed. Browser groups passed 16/16 in SQLite, PostgreSQL and the final container run. SQLite exercised optional Docker execution. Both PostgreSQL checks confirmed the calculator worked without the code panel.

In the ZIP, verification contains separate before and after JSON records, screenshots and the pytest summary. To repeat the container test from the extracted project on Docker Desktop with native Ollama, build both images and use the frontend image tag expected by the recorded test harness. Run only with trusted locally built images in a dedicated environment.

```powershell
docker build -f frontend/Dockerfile.frontend -t agenticaimajorproject-frontend frontend
docker build -f Dockerfile.backend -t adamn-workbench-backend:local .
$env:PYTHONPATH = "."
.venv\Scripts\python.exe -u verification/stack.py
```
