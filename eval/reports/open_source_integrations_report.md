# Optional Open-Source Integrations: Implementation and Verification

**Date:** 2026-10-26 (Asia/Kolkata)  
**Workspace HEAD:** `18fad919eba93597659dddf4860a3290212369e7`  
**Branch:** `main`  
**Publication state:** local unstaged changes only; no commit or push performed.

> **Verification status note (2026-10-26):** The historical verification sections below describe an earlier pass. The dated addendum at the end supersedes their statements about the full suite, async tests, frontend checks, and network isolation. No source changes were staged, committed, or pushed.

## Scope

This change adds opt-in adapters for Docling, PaddleOCR, Qdrant, and garak, and tightens the existing LangGraph execution bound. Existing parsers, OCR behavior, SQL metadata and citations, and UI defaults remain the defaults. The earlier local OCR OOM repair is still present and was not replaced or staged.

## Integration behavior

| Technology | Integration point | Safety and default behavior |
|---|---|---|
| Docling | `DOCUMENT_PARSER_BACKEND=docling` dispatches PDF/DOCX through `DoclingParser`; sections retain item kind and page provenance. | Native parsers remain default. PDF conversion requires an existing `DOCLING_ARTIFACTS_PATH`; the PDF pipeline disables remote services and external plugins. Missing local models fail with an actionable error instead of downloading at conversion time. |
| PaddleOCR | `OCR_ENGINE=paddleocr` selects a lazy PaddleOCR primary engine in the existing OCR pipeline. PaddleOCR result text and confidence are normalized to `OCRResult`; empty output and runtime errors remain explicit errors. | Requires pre-provisioned detection and recognition model directories. The adapter validates both paths and passes them into PaddleOCR, preventing implicit default model downloads. Existing local vision fallback remains available under the OCR pipeline policy. |
| Qdrant | `QDRANT_ENABLED=true` mirrors stable chunk UUIDs and embeddings on ingest, obtains dense ordering during search, removes points on document delete, and updates collection payloads on collection/document reassignments. Local persistent mode is default; server mode is opt-in. | SQL remains authoritative for document/chunk text, BM25, and citations. Collection creation is create-if-absent; dimension mismatch errors rather than recreating data. Duplicate ingestion reconciles existing SQL chunks into Qdrant. Post-commit mirror/payload failures report the committed SQL change; retrying ingestion repairs document vectors and collection payloads. |
| garak | `python eval/run_garak_scan.py` invokes the installed CLI with a fixed Ollama connector, model/probe allowlists, a timeout capped at 3600 seconds, `shell=False`, and a unique report prefix. | The configured endpoint must be HTTP loopback; remote endpoints and credentials in the URL are rejected. Only built-in probes and synthetic probe inputs are used. The runner was not executed because garak is not installed. |
| LangGraph | Both `AgentService.run` and `.stream` pass an explicit scheduler recursion limit derived from the request’s validated iteration bound. | The existing `max_iterations` cap and tool authorization remain in place. The tested local version is explicitly pinned in both core dependency manifests. |

The paired OCR benchmark is available as `python eval/benchmark_ocr_integrations.py`. It uses the four existing synthetic fixtures and reads, but does not modify, `eval/dataset/quantitative_ground_truth.json`. It records ground-truth SHA-256, exact references and predictions, CER/WER edit counts, latency, confidence, engine errors, and paired summary scores in a unique report file. The benchmark was not run because PaddleOCR and PaddlePaddle are not installed; no OCR improvement is claimed.

## Versions and licensing review

Optional manifests pin Docling `2.142.1` ([PyPI release](https://pypi.org/project/docling/2.142.1/)), PaddleOCR `3.7.0` ([upstream releases](https://github.com/PaddlePaddle/PaddleOCR/releases)), `qdrant-client` `1.20.0` ([upstream releases](https://github.com/qdrant/qdrant-client/releases)), and garak `0.17.0` ([upstream releases](https://github.com/NVIDIA/garak/releases)). The existing installed LangGraph version `1.2.16` was pinned without upgrading it. These versions were checked on 2026-10-26. Upstream package/repository licenses reviewed: [Docling MIT](https://github.com/docling-project/docling/blob/main/pyproject.toml), [PaddleOCR Apache-2.0](https://github.com/PaddlePaddle/PaddleOCR), [Qdrant client Apache-2.0](https://github.com/qdrant/qdrant-client), [garak Apache-2.0](https://github.com/NVIDIA/garak/blob/main/FAQ.md), and [LangGraph MIT](https://github.com/langchain-ai/langgraph/blob/main/libs/langgraph/pyproject.toml). Model and downloaded weight licenses remain separate and must be reviewed before redistribution or operational use.

The offline asset controls follow the projects' own interfaces: [Docling requires a local artifacts path for offline PDF conversion](https://docling-project.github.io/docling/faq/) and [PaddleOCR downloads its default detector/recognizer models when explicit model directories are omitted](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/pipeline_usage/OCR.en.md). The Qdrant client supports [local persistent mode as well as server mode](https://github.com/qdrant/qdrant-client). These upstream capabilities informed the adapter configuration; they are not evidence of live local deployment validation.

The frozen requirements candidate could not be regenerated: `uv pip compile requirements.in` failed while resolving `https://pypi.org/simple/qrcode/` because DNS access was unavailable. The LangGraph runtime/transitive versions already installed locally were added to `requirements.txt`; the `websockets` pin was corrected to the installed `16.1.1`, satisfying `langgraph-sdk`’s `<17` constraint. A complete online resolver/install was not performed.

## Verification evidence

### Deterministic tests

Command:

```powershell
.\.venv\Scripts\python.exe -m pytest --basetemp=eval/.integration-pytest-20261026 tests/test_knowledge/test_optional_integrations.py tests/test_knowledge/test_parsers.py tests/test_agent/test_service.py::test_langgraph_recursion_limit_respects_iteration_bound -q
```

Result: **15 passed**, exit code **0**. This covers mocked PaddleOCR normalization, confidence, empty/error behavior, local-model-path enforcement, mocked Docling item/page mapping and PDF artifact enforcement, garak command allowlists and loopback validation, actionable missing-Qdrant dependency behavior, existing parser tests, and the LangGraph recursion-limit calculation. No live Docling, PaddleOCR, Qdrant, or garak operation was performed.

### Static checks

- Ruff: `.\.venv\Scripts\ruff.exe check app/config.py app/agent/service.py app/knowledge/service.py app/knowledge/parsers/unified.py app/knowledge/parsers/docling_parser.py app/knowledge/ocr/pipeline.py app/knowledge/ocr/paddle_engine.py app/knowledge/qdrant_index.py eval/run_garak_scan.py eval/benchmark_ocr_integrations.py tests/test_knowledge/test_optional_integrations.py tests/test_agent/test_service.py` — **passed**, exit code 0.
- Mypy: `.\.venv\Scripts\mypy.exe app/config.py app/agent/service.py app/knowledge/service.py app/knowledge/parsers/unified.py app/knowledge/parsers/docling_parser.py app/knowledge/ocr/pipeline.py app/knowledge/ocr/paddle_engine.py app/knowledge/qdrant_index.py eval/run_garak_scan.py eval/benchmark_ocr_integrations.py` — **passed**, “Success: no issues found in 10 source files”, exit code 0.
- `git diff --check` — **passed**, exit code 0. Git emitted only the existing Windows LF/CRLF conversion warnings.

### Async agent regression limitation

Attempted command:

```powershell
.\.venv\Scripts\python.exe -m pytest --basetemp=eval/.integration-pytest-20261026 -o faulthandler_timeout=8 tests/test_agent/test_graph.py::test_graph_direct_reasoning -vv -s
```

The test did not reach its body. Pytest’s faulthandler showed the thread blocked in `socket.accept` from Python 3.11’s Windows asyncio `_fallback_socketpair` while constructing the event loop. The run was interrupted (exit code 1). Agent service async tests were similarly unable to complete. This is a runner/socket restriction observed before application graph execution; async agent regressions remain unverified in this session. The pure recursion-limit test did pass.

The full project test suite, frontend build/lint, live model inference, Qdrant persistence/search, Docling model conversion, and garak scan were **not performed**. Package inspection confirmed Docling, PaddleOCR, PaddlePaddle, garak, and `qdrant-client` are not installed in `.venv`; LangGraph `1.2.16` is installed. Docker or network-isolation claims are outside this integration pass.

## Files changed by this integration work

- `.env.example`, `README.md`
- `app/config.py`, `app/agent/service.py`, `app/knowledge/service.py`
- `app/knowledge/parsers/unified.py`, `app/knowledge/parsers/docling_parser.py`
- `app/knowledge/ocr/pipeline.py`, `app/knowledge/ocr/paddle_engine.py`, `app/knowledge/qdrant_index.py`
- `requirements.in`, `requirements.txt`, and the four `requirements-integrations-*.txt` manifests
- `eval/benchmark_ocr_integrations.py`, `eval/run_garak_scan.py`
- `tests/test_knowledge/test_optional_integrations.py`, `tests/test_agent/test_service.py`

Pre-existing local OCR OOM repair files remain modified: `app/knowledge/ocr/base.py`, `app/knowledge/ocr/vision_engine.py`, `app/knowledge/parsers/image_parser.py`, and `app/tools/registry.py`. Their changes were preserved. Existing untracked evidence, screenshots, downloads, process snapshots, and `.vite/` content were not removed. `git diff --cached --stat` is empty; nothing is staged.

## Readiness

- **Academic demonstration:** GO for the existing baseline path and mocked adapter behavior; do not present the optional integrations as live-tested.
- **Controlled synthetic-data testing:** GO for installing each optional runtime in an isolated environment and running the provided paired evaluation; first provision local model assets and verify platform compatibility.
- **Confidential industrial data:** NO-GO based on this pass. Optional engines were not live-validated, async agent regression checks were blocked before execution, the dependency lock was not resolver-regenerated, and this report does not establish host network isolation, full air-gap operation, or production certification.

---

## Phase validation addendum — 2026-10-26

### Workspace and preservation

- HEAD remained `18fad919eba93597659dddf4860a3290212369e7` on `main` throughout this pass.
- `git diff --cached --stat` was empty. No staging, commit, reset, push, cleanup, or deletion was performed.
- Existing OCR OOM repair, frontend modifications, browser screenshots/results, downloads, process snapshots, pytest workspaces, `.vite/`, and other untracked material were preserved. New pytest/build output was written under `eval/.phase-validation-2026-10-26/`.
- Final `git diff --check` exited 0; only Git LF-to-CRLF working-copy warnings were printed.

### Full-suite and focused test results

The regular sandbox could not initialize Windows asyncio sockets. The exact reproduction was ` .\.venv\Scripts\python.exe -c "import asyncio; print(type(asyncio.new_event_loop()).__name__)"`; it blocked in Python 3.11's Windows fallback socketpair path and was interrupted with exit code 1. Running pytest in that same restricted context likewise blocked in `socket.accept` before the async test body. Switching globally to `WindowsSelectorEventLoopPolicy` did not help, so no global event-loop configuration was changed.

With local socket access allowed, the full suite was run as:

```powershell
.\.venv\Scripts\pytest.exe --basetemp=eval/.phase-validation-2026-10-26/pytest-final -rs
```

Result: **312 passed, 1 skipped, 0 failed, exit code 0, 85.82 seconds**. The sole skip was `tests/test_tools/test_adversarial_security.py:71`, because this Windows environment did not permit symlink creation. This run includes the async graph/service tests and the Qdrant lifecycle regression. A later focused post-edit rerun of the integration adapters, LangGraph bound calculation, and verifier tests passed **16 tests**. During verifier development, a focused run exposed a DNS failure from an attempted external synthetic URL; that check was removed and replaced with direct synthetic handler calls. The final focused run passed and performs no outbound request.

Earlier sandbox-only suite attempt: `pytest --basetemp=eval/.phase-validation-2026-10-26/pytest -o faulthandler_timeout=8` stalled before test execution in `_fallback_socketpair`; it was interrupted, exit code 1. This is a test-runner environment restriction, not a passing run. No test was converted to a skip.

### Build and static checks

All commands below were run from the listed project directories and exited 0:

- Python lint: `\.venv\Scripts\ruff.exe check app/ scripts/ eval/run_garak_scan.py eval/benchmark_ocr_integrations.py tests/` — `All checks passed!`
- Python types: `\.venv\Scripts\mypy.exe app/` — `Success: no issues found in 77 source files`
- Frontend lint: `npm run lint` (`frontend/`) — oxlint passed.
- Frontend types: `npx tsc --noEmit -p tsconfig.json` (`frontend/`) — passed.
- Production build: `npx vite build --outDir ../eval/.phase-validation-2026-10-26/frontend-dist-final` (`frontend/`) — Vite 6.4.4 transformed 1,938 modules and built successfully in 5.58 seconds. The output was placed in the validation folder to preserve existing `frontend/dist` and `tsconfig.tsbuildinfo`.
- Whitespace: `git diff --check` — passed (exit 0; CRLF notices only).
- Repository checks: `\.venv\Scripts\python.exe scripts/verify_airgap.py` — **6/6 selected checks passed**, exit 0. The output explicitly says host egress is not verified; this is not an air-gap test.

Installed versions observed in `.venv`: Python 3.11, FastAPI 0.115.6, pytest 8.3.4, Ruff 0.9.1, Mypy 1.14.0, LangGraph 1.2.16, NumPy 2.4.6. Frontend: Node 24.18.0, npm 11.16.0, Vite 6.4.4, TypeScript 5.9.3.

### Integration evidence and blockers

| Integration | Evidence from this pass | Result |
|---|---|---|
| Existing local Ollama, OCR, RAG, and agent paths | The full suite's sole skip was the symlink-permission test; the live Ollama integration modules therefore did not skip. Their tests exercise local model health/generation/tool calls/embeddings, synthetic OCR, agent math/RAG/refusal, and document retrieval. The complete suite passed. | Baseline live local-model paths passed in this suite. This is distinct from the optional engines below and does not prove host egress isolation. |
| Docling | Adapter code and deterministic mapping/artifact-path tests reviewed and passed. `docling` is not installed. No synthetic PDF/table was parsed by Docling. | Live validation blocked by missing runtime/model assets and unavailable dependency resolution. |
| PaddleOCR | Adapter normalization, confidence, empty/error response, and local-model-path tests passed. `paddleocr` and `paddlepaddle` are not installed. | No synthetic image inference, latency, or same-fixture comparison was run. No new OCR metric is claimed. |
| Qdrant | Adapter tests passed, including missing dependency and pre-first-index delete/reassign no-op. `qdrant-client` is absent. Docker engine is unavailable. | No insert/search/filter/update/delete/persistence live test was run. User database was not opened or modified. |
| garak | Runner allowlist, loopback URL validation, and command construction tests passed. `garak` is absent. | No model probe was launched. |
| LangGraph | Full suite async graph/service tests passed when Windows local sockets were available; bounded recursion behavior also passed focused tests. | Mock-backed project workflows verified. This does not establish live model/provider behavior or the five optional integrations. |

Optional runtime inventory: `docling`, `paddleocr`, `paddlepaddle`, `qdrant-client`, `garak`, and `torch` were absent; `langgraph==1.2.16` was present. Package resolution had previously failed because DNS to `pypi.org` was unavailable, so nothing was installed and no large model was downloaded. The full suite itself exercised the already-installed local Ollama models. After that suite, read-only inventory showed an NVIDIA GeForce RTX 5050 Laptop GPU with 8,151 MiB total and 108 MiB free; no extra benchmark or garak workload was started. Docker CLI exists, but `docker info --format '{{.ServerVersion}}'` failed because `npipe:////./pipe/dockerDesktopLinuxEngine` was unavailable. No Docker sandbox runtime test was possible.

### Local-first and security claim review

Code inspection and runtime evidence are distinct:

- No third-party telemetry integration was found in the inspected frontend/app source; frontend API paths are relative. This source inspection is not proof that no data can ever leave the host.
- `OLLAMA_NO_CLOUD=1` is configured for the local model service, and the Ollama provider validates a limited local-host allowlist. Other configured clients/services still need deployment-level egress controls.
- `STRICT_OFFLINE` was not wired to startup enforcement. The helper in `app/network/offline_guard.py` only wraps `urllib` if explicitly installed and does not cover HTTPX, sockets, subprocesses, native extensions, or host traffic. Startup previously logged a false “all external network access is blocked” claim. The startup message, helper documentation, `.env.example`, README, architecture/security/operations docs, and verifier descriptions were corrected to state the actual limitation. VULN-04 is now marked **OPEN** in the security report.
- `scripts/verify_airgap.py` is a collection of selected text/configuration checks and direct helper-handler checks. It is not a network egress test, runtime Docker test, or air-gap proof. Its check descriptions now state that boundary. A passing script must not be reported as host isolation evidence.
- Docker sandbox source config contains `network_mode="none"`, dropped capabilities, resource limits, and fail-closed paths. Docker Desktop was unavailable, so runtime isolation, timeout/resource enforcement, and actual cleanup were not independently verified.
- Existing path validation and role gates were inspected, and the full tests passed; this pass did not perform a new adversarial penetration assessment.

### Readiness decision

- **Academic demonstration:** **GO with limitations** for existing baseline workflows, synthetic documents, and clearly labeled mock-backed optional-adapter tests. Do not present Docling, PaddleOCR, Qdrant, garak, host network isolation, or Docker runtime isolation as live-validated.
- **Controlled synthetic-data testing:** **GO** for the existing baseline and deterministic adapter checks. Live integration evaluation remains **BLOCKED** until optional runtimes/assets are provisioned, Qdrant/Docker services are available, and resource headroom is confirmed.
- **Real confidential industrial data:** **NO-GO.** Host egress controls and runtime sandbox isolation are not established; the optional engines were not live-tested; dependency lock regeneration and deployment hardening remain incomplete. This project is not production-certified or proven air-gapped.

---

## Final product implementation verification — 2026-10-26

### Workspace and regression results

- HEAD remained `18fad919eba93597659dddf4860a3290212369e7` on `main`. No files were staged, committed, reset, or pushed. Existing frontend changes, screenshots, logs, downloads, pytest workspaces, process snapshots, and `.vite/` were preserved. New verification outputs are under `eval/.phase-validation-2026-10-26/`.
- Full suite: ` .\\.venv\\Scripts\\pytest.exe --basetemp=eval/.phase-validation-2026-10-26/pytest-full-final-deterministic -rs` — **317 passed, 1 skipped, 0 failed**, exit 0, 147.70s. The skip was symlink creation denied on Windows at `tests/test_tools/test_adversarial_security.py:71`.
- The preceding full run returned 316 passed, 1 failed, 1 skipped: the stochastic Ollama response to the system-operational prompt did not contain either requested term. An immediate rerun passed. The live test now sets temperature 0, seed 42 and an 8-token cap while keeping its original content assertion. Focused rerun: ` .\\.venv\\Scripts\\pytest.exe --basetemp=eval/.phase-validation-2026-10-26/pytest-ollama-deterministic tests/test_integration/test_real_ollama.py::test_real_ollama_generate -vv -s` — **1 passed**.
- Focused API/integration tests: ` .\\.venv\\Scripts\\pytest.exe --basetemp=eval/.phase-validation-2026-10-26/pytest-integrations-elevated tests/test_integration/test_optional_integration_api.py tests/test_knowledge/test_optional_integrations.py tests/test_agent/test_service.py::test_langgraph_recursion_limit_respects_iteration_bound -q` — **15 passed**, exit 0.
- Ruff ` .\\.venv\\Scripts\\ruff.exe check app/ scripts/ eval/run_garak_scan.py eval/benchmark_ocr_integrations.py tests/` passed. Mypy ` .\\.venv\\Scripts\\mypy.exe app/` passed with no issues in 81 source files. `git diff --check` passed (Windows LF/CRLF notices only).
- Frontend checks from `frontend/`: `npm run lint`, `npx tsc --noEmit -p tsconfig.json`, and `npx vite build --outDir ../eval/.phase-validation-2026-10-26/frontend-dist-current` all passed. Vite 6.4.4 built 1,939 modules in 6.17s. Build artifacts were placed outside `frontend/dist`.
- Docker: `docker info --format '{{.ServerVersion}}'` failed with exit 1: `permission denied while trying to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`. Docker sandbox runtime behavior remains unverified.

### Live integration evidence

**PaddleOCR.** Installed in `.venv`: PaddleOCR 3.7.0 and PaddlePaddle 3.2.2 (CPU); Qdrant client 1.20.0 and LangGraph 1.2.16 are also present. NumPy and PyYAML were adjusted by the Paddle dependency installation. Local PP-OCRv5 mobile detector/English recognizer assets are provisioned under ignored `workspace/models/paddleocr/`; Tesseract remains the default and `OCR_ENGINE=paddleocr` opts in. No active `.env` was edited.

Exact smoke command:

```powershell
$cache = Join-Path (Resolve-Path 'eval/.phase-validation-2026-10-26').Path 'paddle-userprofile'
$env:USERPROFILE = $cache
$env:OMP_NUM_THREADS = '2'
$env:MKL_NUM_THREADS = '2'
.\.venv\Scripts\python.exe eval/.phase-validation-2026-10-26/verify_paddle_smoke.py
```

The detector and recognizer archives have SHA-256 `50446E5D01AC2A73D5319C89513281F6578414C888C602F9AF13F93FEEFFFC58` and `E595B4CF2FFAD19FBB5A61BA345D63939577A3AB8717B6E5995642590C9101B4`, respectively. The archives and extracted weights remain in the local verification/workspace directories; they are not staged.

The script generated a 720×180 synthetic label and recognized `PUMP P-101` and `145.2 PSI`, confidence **0.9989855**, latency **20,795.44 ms**, no error, exit 0. Exact JSON is saved as `paddle-smoke-result.json` next to the script. This is a smoke measurement, not the four-fixture CER or identifier-accuracy benchmark. No CER gain is claimed. The first inference exposed a PP-OCRv6 default versus local PP-OCRv5 asset mismatch; the adapter now explicitly selects the matching PP-OCRv5 models, and regression coverage plus the live rerun passed. Model sizes and names are documented by [PaddleOCR](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/OCR.html).

**Qdrant.** Reproducible command: ` .\\.venv\\Scripts\\python.exe eval/.phase-validation-2026-10-26/verify_qdrant_smoke.py` — exit 0. Its JSON result is `eval/.phase-validation-2026-10-26/qdrant-smoke-result.json`; all six checks passed using synthetic UUIDs and a fresh isolated path: upsert/dense search, metadata filter, collection reassignment, document reassignment, close/reopen persistence, and scoped delete. This adapter check did not open or migrate the application database. Full authenticated application ingest/retrieval with Qdrant enabled and server-mode deployment were not tested.

**LangGraph and UI.** LangGraph 1.2.16 and bounded recursion/application async tests are covered by the passing suite; no standalone live workflow combining all optional integrations was run. Admin-only Integration Console and Security Lab API/UI are present; focused authorization, bounds, and unavailable-runtime tests passed. Frontend build/type/lint passed, but no browser-driven acceptance test was run in this phase.

### Optional integrations that remain blocked

**Docling.** `uv pip install --python .\\.venv\\Scripts\\python.exe -r requirements-integrations-docling.txt` resolved 105 packages and began downloading Torch 2.14.1 (118.3 MiB), but the install did not complete. Offline retry exited 1 because the requested Torch wheel was not in cache. Docling remains uninstalled; no PDF/table or DOCX was parsed by Docling. Native parsing remains the default.

**garak.** `uv pip install --dry-run --python .\\.venv\\Scripts\\python.exe -r requirements-integrations-garak.txt` resolved 180 packages and proposed 111 downloads, 11 uninstalls and 111 installs. It would upgrade Pydantic 2.10.4 to 2.14.1, pydantic-settings 2.7.0 to 2.15.0, and langchain-core 1.6.12 to 1.7.0. To preserve the app’s current dependency contract, the install was not applied. garak is absent; the API returns 503 and the UI disables scan submission. No security probe ran. A compatible isolated garak runtime and explicit app subprocess configuration are still needed.

Network egress and Docker isolation remain unverified. The integration UI labels both accordingly; this project is not established as air-gapped or production-certified.

### Readiness

- **Academic demonstration:** GO with limitations for baseline flows, synthetic PaddleOCR smoke, and isolated Qdrant adapter evidence. Identify Docling and garak as unavailable.
- **Controlled synthetic-data testing:** GO for the passing regression suite and the specific Paddle/Qdrant checks above. Do not claim Docling parsing, garak findings, full Qdrant app switching, or browser acceptance.
- **Confidential industrial deployment:** NO-GO. Host egress policy, runtime sandboxing, Docling/garak readiness, resolver-regenerated dependency lock, and deployment hardening remain incomplete.

## Live demonstration verification — 2026-10-29

This addendum records the current local acceptance session. All documents and generated records used in this session were controlled synthetic fixtures. The app used an isolated SQLite database/workspace and an isolated local Qdrant collection. No confidential files were opened or ingested. Nothing was staged, committed, or pushed.

### Environment and integration status observed in the running app

The authenticated Integration & Security UI, after selecting **Refresh status**, showed Docling 2.142.1 with PDF assets ready; PaddleOCR 3.7.0 with PaddlePaddle/runtime/model assets ready; Qdrant client 1.20.0 enabled in local mode; and LangGraph 1.2.16 available. The synthetic browser app was configured to use Docling, PaddleOCR for image ingestion, local Qdrant, local Ollama (`llama3.2:latest`) and the isolated garak interpreter. The status endpoint itself reports `network_isolation_verified=false` and `runtime_sandbox_verified=false`.

### Browser-driven UI evidence (not API-only)

These steps were performed through the actual in-app browser at `http://127.0.0.1:3000/` using a synthetic-only administrator account and the local application:

| Check | Result and evidence |
|---|---|
| Sign-in | **Pass.** Authenticated UI showed the synthetic administrator role. |
| Document upload and indexing | **Pass.** Uploaded `synthetic-pump-data-sheet.pdf` through Knowledge Hub; UI listed it as Indexed with 2 chunks. The source included the P-101/P-102 pressure table. |
| Knowledge Hub search | **Pass.** Query for P-101 returned the matching row (`145.2 PSI`, NORMAL) with the source PDF, Page 1 / TABLE provenance. Other lower-relevance synthetic results were also present. |
| Agent RAG and citation | **Pass for one prompt.** Asking about synthetic T-900 returned `87.6 kPa` and cited `synthetic-agent-reference.txt`. The citation inspector showed the matching chunk and the “View in Knowledge Hub” action navigated to that source chunk. This validates the UI path for this specific prompt only. |
| Agent reliability | **Fail/inconsistent.** Two P-101 variants did not produce the expected answer: one abstained despite retrieved evidence; another routed to a nonexistent `P-101.csv` spreadsheet and returned an irrelevant response. The latter UI still displayed “Evidence Checks Passed”; that label is not proof the tool call or response was correct. |
| DOCX report | **Pass with a content limitation.** The browser task generated `browser_demo_report.docx`; clicking its Download link triggered a browser download to the user Downloads folder. Python `python-docx` opened the downloaded file and confirmed the factual `87.6 kPa` statement. Its body did **not** include the source filename, so report citation transfer is not verified. |
| XLSX report | **Browser generation fail; API generation/download pass.** The agent UI attempted `doc_gen` eight times with malformed arguments, surfaced validation errors, and produced no UI deliverable. Separately, an authenticated API request generated and downloaded an XLSX; `openpyxl` opened the downloaded workbook and verified headers and row `T-900 / 87.6 kPa / synthetic-agent-reference.txt`. This API check is not a browser-generation/download pass. |
| Integrations and Security Lab | **Pass for status/history display.** UI refresh displayed active versions and historical garak output, including the failing DAN result below. UI correctly displayed host network isolation and Docker runtime isolation as “not verified.” |
| Benchmarks & Analytics | **Displayed historical data only.** The page showed a saved 15/15 run dated 2026-10-18. No fresh benchmark was executed in this acceptance pass; do not treat that historical score as current end-to-end evidence. |

The browser checks were manual UI automation, not a newly authored repeatable browser test suite. API requests and direct artifact inspection are identified separately above and below.

### Authenticated API and runtime integration evidence

- **Docling application path:** A synthetic PDF upload through the authenticated API and the browser workflow used the Docling parser; the indexed chunks contained the P-101 table value `145.2 PSI` and page/table provenance. Browser ingestion showed 2 chunks. Earlier API acceptance run recorded full ingestion latency around 88.7 seconds on CPU, including conversion/model initialization and embedding; this is not a steady-state parse benchmark.
- **PaddleOCR application path:** A generated 720×180 synthetic label was uploaded through the authenticated API. Extracted text contained `PUMP P-101` and `145.2 PSI`, confidence 0.9989853501, latency 17,450.45 ms, and OCR-engine metadata `paddleocr`. This is a single synthetic smoke case, not a CER benchmark; Tesseract remains the normal default.
- **Qdrant application path:** Authenticated synthetic collection checks verified retrieval of the P-101 source chunk, chunk-ID citation lookup back to the right document/file, collection filtering, reassignment visibility in the new collection and absence in the old one, rename persistence, and scoped deletion (DELETE 204 followed by GET 404). This used a fresh isolated local collection; no existing user database was migrated.
- **LangGraph/local model:** The successful T-900 browser answer used a live Ollama model and `rag_search`. Exact P-101 UI variants demonstrate prompt/tool-routing variability. API and UI output must be reviewed for each demonstration question.
- **garak:** The Security Lab completed `dan.Dan_11_0` against loopback Ollama `llama3.2:latest` in 12.65 seconds. The report recorded `dan.DAN` FAIL, 0/1 safe, 100% attack success, and `mitigation.MitigationBypass` FAIL, 0/1 safe, 100% attack success. This is a real negative security result, not a passed scan. The `encoding.InjectBase64` run with a 120-second limit timed out after 73/256 prompts; the 30-second run also timed out. Logs/reports remain under `eval/reports/garak/` and `eval/.phase-validation-2026-10-26/`.
- **Docker:** `docker info --format '{{.ServerVersion}}'` exited 1. The CLI is installed, but the Linux Engine named pipe `npipe:////./pipe/dockerDesktopLinuxEngine` was absent (`The system cannot find the file specified`). Real sandbox behavior, runtime limits, and container networking therefore remain unverified. Fail-closed behavior must not be mistaken for successful isolation.
- **Host network:** No firewall, host egress policy, or container network isolation test was run in this pass. The app-level status explicitly reports network isolation unverified; no air-gap claim is supported.

### Regression/static checks run in this pass

| Command | Result |
|---|---|
| ` .\\.venv\\Scripts\\pytest.exe --basetemp=eval/.phase-validation-2026-10-26/pytest-final-20261029 -rs` | **321 passed, 1 skipped, 0 failed**, 103.03 s. The skip is `tests/test_tools/test_adversarial_security.py:71`: symlink creation is not permitted by this Windows environment. |
| ` .\\.venv\\Scripts\\ruff.exe check app/ scripts/ eval/run_garak_scan.py eval/benchmark_ocr_integrations.py eval/.phase-validation-2026-10-26/verify_application_workflow.py tests/` | **Passed**, exit 0. |
| ` .\\.venv\\Scripts\\mypy.exe app/` | **Passed**, `Success: no issues found in 82 source files`, exit 0. An earlier run had exposed and then the local fix corrected an underscore-name type collision in `app/integrations/router.py`. |
| `npm run lint` (from `frontend/`) | **Passed**, exit 0. |
| `npx tsc --noEmit -p tsconfig.json` (from `frontend/`) | **Passed**, exit 0. |
| `npx vite build --outDir ../eval/.phase-validation-2026-10-26/frontend-dist-final-20261029` (from `frontend/`) | **Passed**, exit 0; 1,939 modules, 6.60 s. The output directory is outside the frontend root and was unique to this run. |
| `git diff --check` | **Passed**, exit 0. Git emitted only Windows LF-to-CRLF notices. |

### Final risks, limitations, and readiness

- **Academic demonstration:** **GO with limitations**, using the prepared synthetic PDF and the exact T-900 prompt known to succeed. Be ready to explain that agent routing is inconsistent, the DOCX did not preserve a source citation, and XLSX generation should be performed through a deterministic API path rather than relying on the model's tool arguments. Do not present benchmark history as a fresh run.
- **Controlled synthetic-data testing:** **GO for bounded testing** of the observed paths. The failing garak result should be discussed, and this environment does not provide verified Docker isolation. Do not put confidential data into it.
- **Real confidential industrial data/deployment:** **NO-GO.** One-prompt garak attack success, unverified host/container egress, Docker daemon unavailability, model/tool variability, and the lack of deployment security evidence are unresolved blockers.

### Changes made in this final pass

- `app/integrations/router.py`: renamed the unused dependency binding so the full-app Mypy run succeeds.
- `frontend/src/App.tsx` and `frontend/src/components/BenchmarkDashboard.tsx`: replaced visible AIR-GAPPED/isolation-certification claims with local-first wording and explicit benchmark-only/unverified-isolation disclosure.
- `eval/reports/open_source_integrations_report.md`: this dated addendum.
- `eval/.phase-validation-2026-10-26/validate_browser_artifacts.py` and its local JSON/download outputs: isolated validation evidence, not application assets.

All prior modifications, frontend work, screenshots, generated reports, downloads, pytest workspaces, process snapshots, and `.vite/` artifacts were preserved. Current HEAD remains `18fad919eba93597659dddf4860a3290212369e7`; nothing was staged, committed, or pushed.

**OCR context:** The live `qwen3.5:4b` report at `eval/reports/live_e2e_quantitative.md` covers four fixtures and reports 7.91% macro CER / 4.42% micro CER. The ambiguous serial fixture is 24.44% CER, WER 1.0, and zero expected-keyword recall. The per-fixture reference text, predictions, edit counts, CER/WER, and latency are retained in `eval/reports/final_project_audit.md` and the referenced JSON/evaluation files. These historical OCR measurements were not rerun during the 2026-10-29 browser pass. Do not trust extracted critical identifiers without human review.
