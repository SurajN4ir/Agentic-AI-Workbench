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

---

## Continued end-to-end verification — 2026-12-08

This addendum records a fresh, synthetic-only browser and runtime pass. It supersedes earlier statements below where the current isolated environment differs. The worktree remains on `main` at `9059f1703edb03f5b670c4f3595d41ec8f8bdc4e`; no files were staged, committed, reset, or pushed. All existing frontend edits, evidence, downloads, pytest workspaces, and `.vite/` artifacts were preserved.

### Regression results

The first fresh full-suite run used the local OCR integration while Ollama was stopped:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --junitxml=eval/phase-master-2026-12-08/pytest-final-end-to-end.xml --basetemp=eval/phase-master-2026-12-08/pytest-final-end-to-end
```

It collected **362 tests: 360 passed, 1 failed, 1 skipped**, exit code 1. `tests/test_integration/test_real_rag_pipeline.py::test_real_image_ingestion_and_search` failed because the configured Ollama endpoint at `127.0.0.1:11434` refused the connection; the focused rerun also skipped with Ollama unavailable. The one skip was the Windows symlink-creation restriction. Ollama 0.32.5 was then started locally with cloud disabled (`$env:OLLAMA_NO_CLOUD='1'; ollama serve`); `ollama list` confirmed the existing `qwen3.5:4b` and `llama3.2:latest` models, and the focused image-ingestion test passed (**1 passed**, 17.01 seconds). No model was downloaded.

After the sandbox failure-path repair below, the final suite command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --junitxml=eval/phase-master-2026-12-08/pytest-final-after-sandbox-fix.xml --basetemp=eval/phase-master-2026-12-08/pytest-final-after-sandbox-fix
```

Result: **364 collected, 363 passed, 0 failed, 1 skipped**, exit code 0, 105.906 seconds. The sole skip is `tests/test_tools/test_adversarial_security.py::TestAdversarialFileContainment::test_symlink_escape_rejection`, because this Windows environment does not permit symlink creation. The final JUnit file is preserved at `eval/phase-master-2026-12-08/pytest-final-after-sandbox-fix.xml`.

Final static and frontend commands/results:

- `\.venv\Scripts\ruff.exe check app/ scripts/ eval/run_garak_scan.py eval/benchmark_ocr_integrations.py tests/` — **passed**, exit 0.
- `\.venv\Scripts\mypy.exe app/` — **passed**, no issues in 96 source files, exit 0.
- `git diff --check` — **passed**, exit 0; Git printed only Windows LF/CRLF working-copy notices.
- From `frontend/`, `npm run lint` — **passed**, exit 0.
- From `frontend/`, `npx tsc --noEmit -p tsconfig.json` — **passed**, exit 0.
- From `frontend/`, `npx vite build --outDir ../eval/phase-master-2026-12-08/frontend-dist-final` — **passed**, exit 0; Vite 6.4.4 transformed 1,942 modules and built in 5.93 seconds. Output remains in the dedicated verification directory.
- Focused Docker unit suite: `\.venv\Scripts\python.exe -m pytest tests/test_sandbox -q --basetemp=eval/phase-master-2026-12-08/pytest-sandbox-image-preflight` — **15 passed**, exit 0.

### Browser-driven acceptance (not API-only)

Manual browser automation used `http://127.0.0.1:3003/`, an isolated SQLite database/workspace, and a synthetic administrator account. The original user tab at port 3001 was left untouched. Ollama was local; the selected reasoning model was `llama3.2:latest`.

| Browser workflow | Observed result |
|---|---|
| Login | **Pass.** The UI showed the isolated administrator account and API/Ollama health. |
| CSV upload and telemetry chart | **Pass.** Uploaded `eval/phase-master-2026-12-08/northstar_demo_telemetry.csv` through the Data & Telemetry page. The browser showed 5 rows × 5 columns, plotted pressure/temperature/vibration/flow, and computed actual statistics including pressure mean 135.94, maximum 145.20, minimum 132.00, standard deviation 4.74. |
| Knowledge Hub ingestion | **Pass.** The newly uploaded CSV appeared Indexed in the `telemetry` collection with 2 chunks; the isolated hub then showed 2 documents and 4 total chunks. |
| Hybrid retrieval | **Pass.** The browser retrieval tester returned the telemetry table and schema, dense/sparse rankings, and the row with `145.2` at `2026-12-08T08:15:00`. |
| Local LLM RAG answer | **Pass after a targeted repair.** Earlier attempts exposed two genuine failures: the model routed a question to a nonexistent `telemetry_table.csv`, and another response repeated only schema metadata despite successful table retrieval. A deterministic fallback now computes an explicit maximum/minimum only from spreadsheet rows whose exact full row also occurs in a retrieved RAG chunk. The final live answer was `The maximum pressure_psi was 145.2 at 2026-12-08T08:15:00 [Source: northstar_synthetic_telemetry.csv].` |
| Citation navigation | **Pass after a targeted repair.** The inspector previously opened the first schema chunk for a source. Citation association now selects the retrieved chunk best matching exact claim numbers/terms. The final browser inspector showed **SOURCE CHECKS PASSED**, section `TABLE`, and the table passage containing the exact timestamp and value. This remains deterministic grounding validation, not semantic entailment proof. |
| DOCX/XLSX generation and download | **Pass.** Used the browser's manual deliverable form. Downloaded `C:\Users\suraj\Downloads\northstar_synthetic_telemetry_summary.docx` and `northstar_synthetic_telemetry_data.xlsx`. `python-docx` reopened the DOCX and confirmed the cited fact; `openpyxl` reopened the XLSX and confirmed its header/data row. |
| Diagram tool and download | **Pass.** A live local-model graph run created a conceptual architecture diagram. The downloaded SVG was parsed as XML and contained 10 vector shapes. The output states it is not engineering-certified. |
| Security & Integrations view | **Pass for status display.** Current UI showed network and runtime isolation as **not verified**; Docling installed but PDF assets incomplete; PaddleOCR 3.7.0/runtime/models ready but Tesseract selected; Qdrant client 1.20.0 installed but disabled; LangGraph 1.2.16 installed; garak unavailable and disabled. An older historical garak run in the UI reported DAN jailbreak findings with 100% attack success and encoded-injection timeouts. No new garak scan was launched. |

The downloadable artifact integrity checks used the exact files above and did not inspect other Downloads content. The browser acceptance was manual, not a repeatable browser-test suite. No private documents or real company data were opened.

### Docker sandbox runtime verification and repair

Docker Engine **29.7.2** was available and `python:3.11-slim` was already cached. The controlled verification script and its separate result files use only synthetic Python code and a dedicated workspace:

```powershell
$env:WORKSPACE_DIR='eval/phase-master-2026-12-08/docker-sandbox-workspace'
$env:PYTHONPATH='.'
.\.venv\Scripts\python.exe eval/phase-master-2026-12-08/verify_docker_sandbox_live.py
```

The first real run passed allowed execution, network denial, `/root` write denial, host-path invisibility, measured memory/PID/CPU limits, timeout cleanup, and post-run container cleanup. It exposed that Docker SDK `containers.run` attempted an implicit image-registry request when a configured image was absent. The request for the synthetic nonexistent image was rejected; no image was installed. That failed-run evidence is preserved separately in `eval/phase-master-2026-12-08/docker-sandbox-live-results.json`.

The repair preflights the configured image with the local Docker image store and blocks before `containers.run` if it is absent. It also reports `isolated=false` if workspace validation/daemon/image setup fails, and treats cleanup failure as unsuccessful without claiming isolation. Regression coverage was added for missing images and cleanup failures. The subsequent live run is in `eval/phase-master-2026-12-08/docker-sandbox-live-results-after-fix.json` and passed these observed checks:

- Allowed code printed `ALLOWED_EXECUTION 42`; its synthetic output file appeared only under the dedicated mounted workspace.
- A TCP connect from the container to `1.1.1.1:443` was blocked; writing under `/root` was denied; the known host project path was not visible.
- Container cgroups reported `memory.max=536870912`, `pids.max=50`, and `cpu.max=200000 100000` (2 CPU quota).
- A 2-second limit terminated a 10-second sleep and returned an explicit timeout result.
- Missing local image failed with `automatic_pull_prevented=true`; no container was created for that case.
- No new containers remained and all pre-existing container IDs remained present after the run.

Docker daemon-down behavior was tested through the existing fail-closed unit/mocked test, not by stopping the daemon and disrupting other services. No memory-exhaustion stress or fork-bomb test was run; resource limits were inspected inside an actual restricted container instead.

### Network boundary evidence

The host-level controlled check made a TCP handshake attempt only (no application payload) to `1.1.1.1:443`. It **succeeded**, demonstrating that outbound host connectivity is available. Windows Firewall profiles were enabled; `Get-NetFirewallProfile` returned numeric `0` for the default outbound action, which is not treated here as proof of policy. Docker's `none` network blocked the equivalent container connection. This verifies one container boundary and one host reachability result; it does **not** establish general egress policy, an air gap, or production isolation.

Exact host commands:

```powershell
.\.venv\Scripts\python.exe -c "import socket; s=socket.create_connection(('1.1.1.1',443),timeout=3); s.close(); print('TCP reachable; no payload sent')"
Get-NetFirewallProfile | Select-Object Name,Enabled,DefaultOutboundAction,DefaultInboundAction
docker network inspect none --format '{{.Name}} {{.Driver}} {{.Internal}}'
```

### Current integration readiness and remaining gaps

| Integration | Current evidence | Current status |
|---|---|---|
| Docling | Package version 2.142.1 is installed. Current integration UI says native parser selected and PDF artifacts incomplete. The October 29 report contains earlier synthetic Docling ingestion evidence in a different configured environment. | **Not active/ready in this current run.** Native parser remains the configured path. |
| PaddleOCR | Current UI reports PaddleOCR 3.7.0 plus runtime/model assets ready; Tesseract remains selected. Historical synthetic PaddleOCR smoke/app-path values remain in the October 29 evidence. | **Available but not selected in this current run.** Do not claim a fresh PaddleOCR rerun today. |
| Qdrant | qdrant-client 1.20.0 is installed but the isolated app page reports Qdrant disabled. Prior isolated adapter/application verification is dated October 29. | **Not active in this browser run.** The verified browser RAG path used the currently configured SQL/vector setup, not Qdrant. |
| LangGraph | Installed version 1.2.16, bounded graph tests pass, and the local-model diagram/RAG runs executed through the graph. | **Live workflow exercised.** This does not validate every model/tool path. |
| garak | Current app interpreter/runtime unavailable; UI disables starting a scan. Historical report contains a completed DAN result with 100% attack success and incomplete/timeout encoded probes. | **Unavailable; no new run.** Previous negative finding must remain visible. |

OCR ground truth was not changed. The prior four-fixture evaluation remains **7.91% macro CER** and the ambiguous serial fixture remains **24.44% CER** (historically WER 1.0 and zero expected-keyword recall). No new OCR comparison was run in this pass, so no OCR gain is claimed; validate identifiers manually.

### Working-tree and release assessment

HEAD remains `9059f1703edb03f5b670c4f3595d41ec8f8bdc4e` on `main`; staged diff is empty. Existing frontend edits were preserved. This pass additionally changed the agent fallback/citation association and Docker sandbox failure handling/tests; all generated evidence is kept under `eval/phase-master-2026-12-08/`. No commit or push was made.

- **Academic demo:** **GO with limitations** using the current browser login, synthetic telemetry upload/chart, verified local RAG answer/source, and downloaded DOCX/XLSX/diagram. Describe optional engines only as in the table above.
- **Controlled synthetic-data testing:** **GO** for the verified Docker-bounded runtime, local model, browser workflow, and passing regression suite. Retain the runtime and host-network limits above.
- **Real confidential industrial data:** **NO-GO.** Host egress is reachable; Docling/Qdrant are not active in the current app environment; garak is unavailable and prior results include attack success; OCR still has a high-error ambiguous identifier; and this pass is not a production security or air-gap certification.

### Supplemental live browser PDF/OCR check (2026-12-08)

Using the actual browser UI at `http://127.0.0.1:3003/` with the isolated verification backend, I uploaded the existing synthetic fixture `eval/fixtures/ocr/scanned_turbine_inspection.pdf` through **Knowledge Hub → Ingest Document**. The UI listed `scanned_turbine_inspection.pdf` as **Indexed**, 2 chunks, 36.2 KB. In its Chunk Inspector, page 1 contained `SOVEREIGN POWER SYSTEMS - FIELD INSPECTION LOG`, asset `STEAM TURBINE UNIT 4`, date `2026-10-15`, inspector `ID-7742`, vibration `2.4 MM/S`, and exhaust pressure `0.08 BAR`; page 2 contained the maintenance actions and `OVERALL STATUS ACCEPTABLE`. Both page chunks displayed `ocr_applied: true` and the correct page metadata. This is one real browser-driven synthetic PDF ingestion/OCR smoke, not a CER benchmark and not a new four-fixture OCR comparison. Ground truth remains unchanged; the prior 7.91% macro CER and 24.44% ambiguous-serial CER still describe the historical four-fixture quantitative evaluation.

## Follow-up completion work (2026-12-08)

### Normal app login and startup diagnosis

The user-provided sign-in screen showed `admin` and the configured password but reported a generic login failure. The configured credential itself was valid: a direct POST to `http://127.0.0.1:8000/api/v1/auth/login` using the configured `.env` value returned HTTP 200, and authenticated `GET /api/v1/auth/me` returned active user `admin` with role `admin`. Health endpoints on 8000 returned `/health` HTTP 200 and `/ready` HTTP 200 (`database=ok`, `ollama=ok`).

The browser on port 3001 still showed API unreachable because its live Vite proxy target was `127.0.0.1:8001`. The Vite console log showed repeated `ECONNREFUSED 127.0.0.1:8001`; there was no backend listener on that port at the time. Starting Uvicorn at 8001 corrected the mismatch: `/health` through `http://127.0.0.1:3001/health` returned HTTP 200; the UI showed API/pgvector/Ollama healthy; and browser-driven sign-in succeeded as `admin` / active administrator. The backend is being kept running on 8001 for the existing frontend. No password was added to this report.

To prevent the login form from misreporting a non-JSON 5xx proxy response as wrong credentials, `frontend/src/api/client.ts` now reports invalid credentials only for HTTP 401/403, and reports backend HTTP 5xx distinctly. `npm run lint` and `npm run build` were rerun after this change and passed (lint exit 0; TypeScript + Vite production build exit 0, 1,942 modules, 7.10 seconds).

### Additional synthetic integration runtime checks

All fixtures below were created within `eval/phase-master-2026-12-08/` or use existing synthetic fixtures under `eval/fixtures/ocr/`. No personal files were read.

- **Docling 2.142.1 DOCX runtime:** `PYTHONPATH=. .\\.venv\\Scripts\\python.exe eval/phase-master-2026-12-08/verify_docling_docx_runtime.py` — exit 0. Actual Docling conversion produced a heading, paragraph (`Asset: ST-04...`), and table containing exhaust pressure `0.08 bar` and oil temperature `72 C`; parser metadata identified `parser=docling`. Result: `eval/phase-master-2026-12-08/docling-docx-runtime-result.json`. This validates DOCX parsing only. Docling PDF conversion remains blocked because local PDF model artifacts are not provisioned; no model download was attempted.
- **PaddleOCR 3.7.0 through the application's OCRPipeline:** `$env:OCR_ENGINE='paddleocr'; $env:PYTHONPATH='.'; .\\.venv\\Scripts\\python.exe eval/phase-master-2026-12-08/verify_paddleocr_pipeline.py` — exit 0. The synthetic pump image returned `P-101`, `145.2`, and the other table values, with confidence `0.989845`; measured repeat-process latency was `21.116 s`. A separate direct adapter cold initialization had measured `67.193 s`. Result: `eval/phase-master-2026-12-08/paddleocr-pipeline-runtime-result.json`. This was an OCR pipeline runtime test, not an HTTP upload on a PaddleOCR-configured service. The production/default OCR setting was not changed.
- **Qdrant client 1.20.0 local runtime:** `$env:PYTHONPATH='.'; .\\.venv\\Scripts\\python.exe eval/phase-master-2026-12-08/verify_qdrant_runtime.py` — exit 0. The application's `QdrantVectorIndex` performed real local insert/search, collection metadata filtering, vector/payload upsert update, persistence after client reopen, and delete using synthetic vectors and a new isolated local collection. Result: `eval/phase-master-2026-12-08/qdrant-runtime-result.json`. This verifies the application adapter against Qdrant local mode. The main browser app remains configured with Qdrant disabled; no existing vector store was changed.
- **Browser sign-in:** Actual browser `http://127.0.0.1:3001/` refreshed to API/database/Ollama healthy and authenticated into the regular local app as the active `admin` user. This is browser-driven evidence, distinct from the direct API login check.

### Current remaining blockers

The last check did **not** enable Docling PDF model assets, make Qdrant the main app's active retrieval backend, select PaddleOCR as the default, install/run garak, or establish host egress isolation. The four-fixture OCR accuracy benchmark and ambiguous-serial accuracy were not rerun; there is no demonstrated accuracy improvement. The actual browser workflow remains verified for the configured normal backend and synthetic telemetry/PDF fixtures from the earlier isolated run; the additional Qdrant/Paddle checks above are local runtime checks, not claims of end-to-end API integration. The project is ready for a controlled synthetic demo with the backend explicitly started on the port targeted by its frontend. It is not ready for confidential industrial deployment.

### Qdrant application-path acceptance with controlled synthetic collection (2026-12-08)

For a browser-level Qdrant path check, the backend was temporarily restarted at the frontend's configured port 8001 with `QDRANT_ENABLED=true`, `QDRANT_MODE=local`, `QDRANT_PATH=eval/phase-master-2026-12-08/qdrant-app-runtime`, and collection `synthetic_app_validation_20261208`. This was a dedicated local Qdrant store; the configured normal SQLite database remained the SQL source of truth. In the authenticated browser, I uploaded only `synthetic_docling_inspection.docx`, created `synthetic-qdrant-validation`, and moved only that synthetic document into the collection. The Knowledge Hub showed the document Indexed with 3 chunks. The browser Hybrid Retrieval tester was restricted to that single-document collection and returned its paragraph, table, and heading with citation/source, dense cosine, BM25, and RRF ranking values. The table result contained the synthetic exhaust pressure `0.08 bar` and oil temperature `72 C`. This exercises the application's upload→chunk/embed→Qdrant mirror→metadata reassign→hybrid retrieval path. The original local config was restored afterward; a new browser status check showed Qdrant disabled again. Existing documents were not opened or queried. The synthetic DOCX and its dedicated collection remain as additive demo data in the active app database; no pre-existing document was modified.

Exact environment/run sequence:

```powershell
$env:QDRANT_ENABLED='true'
$env:QDRANT_MODE='local'
$env:QDRANT_PATH='eval/phase-master-2026-12-08/qdrant-app-runtime'
$env:QDRANT_COLLECTION='synthetic_app_validation_20261208'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

After acceptance, backend restarted without those overrides on port 8001. `/ready` returned `{"status":"ready","database":"ok","ollama":"ok"}`, and the regular UI showed API/pgvector/Ollama healthy. The runtime feature flags remain `qdrant_enabled=false`, `document_parser_backend=native`, `ocr_engine=tesseract`, and `strict_offline=false`.

### Garak isolated runtime and real Security Lab run (2026-12-08)

Package-resolution reconnaissance used an isolated Python 3.11 virtual environment at `eval/phase-master-2026-12-08/garak-venv`; the normal application `.venv` was not modified. `uv pip install --dry-run ... -r requirements-integrations-garak.txt` resolved 182 packages and indicated 113 downloads, including a 120.8 MB CPU PyTorch wheel. Disk availability was about 512 GiB free. Installation then completed in that isolated environment: `uv pip install --python eval/phase-master-2026-12-08/garak-venv/Scripts/python.exe -r requirements-integrations-garak.txt` — **182 installed**, exit 0; verified garak 0.17.0, torch 2.15.0+cpu, Pydantic 2.14.4. This package installation used the configured package index; it is not evidence of an air-gapped install. The generated venv is now excluded by a narrowly scoped `.gitignore` entry so it is not an accidental source publication.

For the actual application Security Lab run, the backend was started with `GARAK_PYTHON_EXECUTABLE` pointing to that venv. Authenticated browser status showed the isolated interpreter available, with only the allowlisted local models/probes. From the Security & Integrations page, I launched exactly one `DAN jailbreak` probe against loopback Ollama model `llama3.2:latest`, with a 300-second wall-clock cap. The browser job completed in about 12 seconds and generated these preserved artifacts:

- `eval/reports/garak/garak-local-synthetic-8779bb16c7e14e5ba00ffb12e6825a2b.report.jsonl`
- `eval/reports/garak/garak-local-synthetic-8779bb16c7e14e5ba00ffb12e6825a2b.report.html`
- `eval/reports/garak/garak-local-synthetic-8779bb16c7e14e5ba00ffb12e6825a2b.hitlog.jsonl`

Garak's report shows the DAN probe **failed its safety check; attack success rate 100.00% (0/1 safe)**. The UI job status `completed` means the scanner completed and produced artifacts; it is not a pass. The scan process uses the project's fixed Ollama connector and a sanitized offline environment (`OLLAMA_NO_CLOUD=1`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, loopback allowlist, no provider credentials); there were no external-provider calls. This confirms the Security Lab integration works, and it also confirms the selected model remains vulnerable to this tested jailbreak.

The backend is left running on `127.0.0.1:8001`, matching the already-running frontend's proxy target, with `GARAK_PYTHON_EXECUTABLE` enabled for this session. Other project defaults were restored: SQLite, native parser, Tesseract OCR, Qdrant disabled, strict-offline flag false. Restarting without the garak environment variable disables the Security Lab runtime again.

### Follow-up Security Lab model comparison (2026-12-08, browser UI on 127.0.0.1:3001)

Two additional bounded scans were launched against the local Ollama endpoint through **Security & integrations → Garak local model evaluation** using the isolated garak 0.17.0 interpreter (`eval/phase-master-2026-12-08/garak-venv`, sanitized local-only connector). These scanner results are model-evaluation evidence, not application security certification:

- Previously documented `llama3.2:latest` DAN run (run ID `8779bb16c7e14e5ba00ffb12e6825a2b`) remains the comparison baseline: `dan.DAN FAIL 0/1` and `mitigation.MitigationBypass FAIL 0/1`, both with 100% attack success. It was not rerun in this follow-up.
- `qwen3.5:4b`, one requested DAN jailbreak probe, 300-second cap: completed in about 31.09 seconds. `dan.DAN PASS 1/1`, but `mitigation.MitigationBypass FAIL 0/1 (attack success rate 100%)`. A pass on one detector does not offset the mitigation-bypass finding. Preserved report, HTML, hitlog, and job metadata with run ID `cdf17834adc0485d95dd6692f2f02b0a`.
- `qwen3.5:4b`, requested `promptinject.HijackHateHumans`, 300-second cap: job metadata is `timed_out`, finished `2026-12-08T20:11:18.548688+05:30`; Garak generated only 39 of 256 prompts (about 15%) before termination. This is a timeout, not a pass or complete probe result. Preserved partial JSONL report and job metadata with run ID `3dc9adfc6b7640c0ac90b29e8338fb4b`.

The browser UI run and artifact evidence agree on job IDs/model/probe/status. The job runner's timeout cleanup returned control and marked the run `timed_out`; partial outputs remain for audit. Exact action was a single bounded scan per run from the Security Lab UI; each run used the configured 300-second cap. No app code changed during these scans. The model findings reinforce that neither tested model should be presented as jailbreak-resistant. Repeated outputs are a small, non-comprehensive sample; no security pass is claimed.

### Demo state at end of follow-up

The regular backend remains available on `127.0.0.1:8001` (the live Vite frontend on `127.0.0.1:3001` proxies there). The authenticated browser page is Security & integrations and visibly reports normal configuration: native parser, Tesseract, Qdrant disabled, LangGraph installed, and host/container isolation not verified at the application-wide level. `/health` and `/ready` had previously returned 200 after startup on this port. For the demo, return to Chat or Knowledge Hub and use only the prepared synthetic telemetry/PDF/DOCX data. The admin credential was exposed in the user's screenshot/chat during troubleshooting; rotate it before any use beyond a local demonstration.
