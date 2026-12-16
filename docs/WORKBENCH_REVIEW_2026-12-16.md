# ADAMN engineering handoff · 16 December 2026

Local branch feat/adamn-master-build at 6ce3bde6a66323bb2e1ae8c4d02f780b269d5bf5. The checkout already contained substantial unpublished changes. The revision alone does not include this work. No staging, publication, migration of user data or public deployment.

## Start and demonstrate

Use the prepared Windows repository root. Run **ollama list**. If the service is stopped run **ollama serve** in its own terminal. Verify llama3.2:latest, all-minilm:l6-v2 and qwen3.5:4b. After frontend changes run **npm.cmd --prefix frontend run build**. Use one launcher.

- **START_DEMO.bat** creates an empty synthetic workspace at http://127.0.0.1:8002 with user demo and a random password printed in the console. Keep the console open.
- **START_PRACTICE.bat** uses port 8003 and the demo password chosen on first start.
- **START_TRAINING.bat** uses port 8004 with admin, analyst and user accounts. Passwords print on first creation only. Use a fresh demo if you do not have them. The launchers configure SQLite, local secrets and loopback Ollama. Training disables sandbox and Qdrant. Use a single process per SQLite workspace.

Upload demo_assets/P402_limits.txt in Chat. Wait for indexing. Ask “According to P402_limits.txt, what is the bearing temperature limit for P-402? Cite the document.” Compare 75 C with the actual chunk. Close the detail, then the inspector. Rename the chat, reload, export to Word and reopen it from Deliverables. Under Data & Files load demo_assets/P402_readings.csv and compare 57.2 and 79.4. Inspect eval/fixtures/ocr/table_pump_telemetry.png under Vision. Verify 145.2 against the original.

For a new system see [setup](../SUBMISSION.md) and [private Docker pilot](../DEPLOYMENT.md). Use fresh volumes, protected unique secrets and backups. Test migrations on copies. Keep test evidence and old build caches private. Production needs separate network enforcement, TLS, access review and backup restoration tests.

## Architecture and implementation checklist

The Windows launcher serves the Vite-built React UI and FastAPI together. SQLAlchemy persists identities, chats, jobs and evidence in SQLite for practice or PostgreSQL with pgvector for the pilot. Ollama supplies inference and embeddings. LangGraph dispatches bounded role-checked tools. The knowledge service parses, indexes and retrieves documents. Citation checks link supported claims to chunk IDs. Artifact generation writes session files. Docker execution is optional.

[Control inventory](ADAMN_CONTROLS.md) indexes 253 static JSX control and callback sites. It groups API calls, state, expected access and browser coverage by module. Dynamic controls and exact permissions per callback need manual review.

| Group | Retained and connected functions | Verification and open work |
|---|---|---|
| AI Chat | Attachments, SSE token streaming, cancel button (`/api/v1/agent/cancel`), recent history search, rename, delete history, copy, save, edit, zero-CDN Markdown + syntax highlighting, evidence drawer | Reload, rename, SSE streaming, Markdown/code rendering, and user-scoped cancel verified. Live mid-tool subprocess termination requires further testing. |
| Overview | Health, summary, benchmarks and activity | Live location host binding and approval status verified. Historical benchmarks are separate from current workload. |
| Knowledge Hub | Collections create/edit, ingestion job queue + retry, documents, chunks, search, reindex | PDF and TXT citation navigation plus failed-job retry verified. Full multi-tenant collection permission matrix remains open. |
| Workflows & Tasks | Investigations, assets, approvals, route inspector | Synthetic fleet, risk view, investigation, approval rejection and PDF. No general scheduling claim. |
| Data & Files | Deterministic `200k`-row pandas/NumPy profiling, interactive SVG charts with hover crosshairs/tooltips, per-session DB persistence (`chart_state_json`), vision history, calculator, optional Python | CSV, chart persistence, interactive hover tooltips, OCR history, calculation and browser Docker execution verified. Exhaustive dataset permutation testing remains open. |
| Deliverables | Owner file library, format filter, sort, pagination (`12/page`), rich previews, delete, download, reopen chat | Word/XLSX/PPTX/PDF downloads, rich previews, and delete endpoint verified. |
| Security & Audit | Observability, evaluations and personal security for non-admins | Audit logging, observability, and benchmark views exercised. No fresh garak campaign. |
| Administration | Governance, accounts, models and integrations | Dashboard access and model refresh. Exhaustive MFA and user lifecycle tests remain open. |

Removed the flat rail, standalone sandbox navigation, shared spreadsheet filename lookup and false empty-answer success. Kept calculation tools under Data & Files. History deletion retains the session binding when files exist. A reserved retained-files title hides empty history, an interim approach. Administrators retain direct artifact read and knowledge privileges under existing policy. Personal chats and direct tool execution check ownership. Workspace membership alone does not establish tenant isolation.

## Commands and local evidence

~~~powershell
.venv\Scripts\python.exe -m pytest -rs --basetemp "eval/.completion-fallback-$([guid]::NewGuid())"
.venv\Scripts\python.exe -m pytest tests/test_agent -rs --basetemp "eval/.completion-stream-$([guid]::NewGuid())"
.venv\Scripts\ruff.exe check app tests scripts/submission_check.py scripts/check_ingestion_restart.py
.venv\Scripts\mypy.exe app
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
git diff --check
.venv\Scripts\python.exe -u -m scripts.submission_check
.venv\Scripts\python.exe -u -m scripts.submission_check --postgres
.venv\Scripts\python.exe -u -m scripts.check_ingestion_restart
.venv\Scripts\python.exe -c "from scripts import verify_docker_sandbox_runtime as v; import uuid; v.OUTPUT=v.Path('eval/.completion-docker-'+uuid.uuid4().hex+'.json'); print(v.OUTPUT); raise SystemExit(v.main())"
~~~

Chromium used new credentials and isolated storage. Paths below sit under eval/ with checks.json, backend.log, screenshots and downloads. Keep these local.

- A, B and F passed. Chromium logged in, uploaded, observed citations, opened exact evidence, reloaded, renamed and downloaded. The generated Northwind PDF contained GX52 and 64 days. Word contained 75 and the source. Excel contained P-402 and 79.4. PowerPoint contained 79.4. Investigation PDF contained the 4.4 C difference and source.
- C and D passed for selected fixtures. Vision extracted P-101 and 145.2 and history persisted on revisit. The investigation invoked retrieval, supported review and completed a rejection. The SQLite run v5h0jb_2 recorded one verified and two flagged citations in an investigation. Human review is required. A validated retrieval excerpt can replace unsupported generated prose.
- E passed 12/12 with Docker, including execution, restrictions, network flags, filesystem limits, resources, timeout, cleanup and missing daemon/image behavior. Evidence .completion-docker-3d9b1ee286ad4729a6c6ac601c34efa1.json. Production-mode browser testing verified the calculator and absence of sandbox UI.
- G passed selected two-user API tests including retrieval, chat ownership, library, tool dispatch and retained files. Windows symlink creation was not permitted. No multi-tenant certification.
- H included routing tests and a live AgentGraphBuilder.reason_node check with intentionally missing adamn-missing-fixture:never. With fallback configured, llama3.2:latest returned 27 characters. With no fallback the node returned error. Vision fallback now explicitly warns that the image was not analyzed and disables tools for that call. Low-memory handling has deterministic tests. No intentional live memory exhaustion.
- I passed. .completion-restart-3er0zybq recorded an authenticated 202 upload, terminated only its disposable server, checked the retained original, then confirmed failed/Interrupted and instructions through the restarted API. SQLite only. PostgreSQL requires multi-worker recovery.
- J remains open. Docker restrictions do not cover Windows, Ollama, the browser or the API. No host firewall changes or packet capture. Ollama startup showed update activity. No zero-egress guarantee.
- K passed the selected groups including Ctrl-K and Knowledge Hub width checks at 1024 and 390 pixels. Remaining accessibility and per-control verification are open.
- Chromium SQLite .completion-browser-v5h0jb_2 passed 19 browser groups plus one startup check. PostgreSQL .completion-browser-wvnxnutb passed 19 groups using migrations 0001–0004 on disposable pgvector. Both exited 0 without captured page errors or HTTP failures. These runs preceded the last text-only vision fallback revision.
- Earlier failures retained. Artifact and sandbox tests initially failed on unowned directories (385 passed, 2 failed, 1 skipped). Fixtures now establish ownership before writing and use a fresh sandbox ID. Explicit orphan rejection is tested. Browser runs .completion-browser-vl7vwglk, .completion-browser-uvu_x6wd and .completion-browser-5aso12ic exposed modal-close sequencing. The harness verifies the exact chunk and closes both overlays. A calibration lookup triggered unnecessary Python attempts. The corrected named-document lookup used retrieval. A later suite found the disabled text fallback (391 passed, 1 failed, 1 skipped). Restored the supported path and added warning assertions.
- Installed package metadata includes Docling 2.142.1, PaddleOCR 3.7.0, PaddlePaddle 3.2.2, Qdrant client 1.20.0 and LangGraph 1.2.16. LangGraph was exercised live. Native PDF, pgvector and local vision results cannot be attributed to optional adapters. See [previous integrations](../eval/reports/open_source_integrations_report.md) for historical runs including isolated garak.

## Final results

- Python collected 393, passed 392, skipped 1, failed 0, errors 0 in 178.45 s, exit 0. Windows denied symlink creation in tests/test_tools/test_adversarial_security.py line 71. The earlier focused agent run passed 43 tests.
- Final SQLite .completion-browser-9tysaahv passed 19 Chromium groups and the startup check with exit 0. The investigation logged one verified and one flagged citation. The independent PDF lookup passed and the library Word download matched the original. No page errors or HTTP failures captured.
- Ruff, Mypy (113 source files), frontend lint, TypeScript and Vite build and git diff --check exited 0. Git emitted line-ending warnings. Port 8004 returned ready, database ok and Ollama ok. Chromium rendered Sign In on that profile. Credentials and uploads were exercised on disposable instances.
- Go for a supervised academic demo and isolated synthetic testing. No-go for confidential industrial deployment pending the access, network, operational recovery, dependency security and model reliability work above.

## Files touched in this pass

- app/agent/{citation_validator,graph,prompts,router,service,state}.py, app/analytics/router.py and app/routing/service.py
- app/artifacts/{generator,models,router,service}.py and app/sessions/{models,router,service}.py
- app/tools/{interface,registry,router,spreadsheet}.py, app/main.py and alembic/versions/0005_session_chart_state.py
- frontend/src/App.tsx, frontend/src/api/client.ts, frontend/src/components/{DatasetChart,Deliverables,KnowledgeHub,MarkdownRenderer,OperationsOverview,TelemetryAnalyzer,VisionStudio}.tsx
- scripts/submission_check.py and scripts/check_ingestion_restart.py
- tests/test_agent/test_phase_d_orchestration.py, tests/test_artifacts/test_security_and_downloads.py, tests/test_identity/test_golden_path_security.py, tests/test_tools/test_registry.py and tests/test_routing/test_comprehensive_routing.py
- README.md, .gitignore, docs/ADAMN_CONTROLS.md, docs/PHASE_II_REPORT_UPDATES.md and this file. Disposable verification output is local evidence.
