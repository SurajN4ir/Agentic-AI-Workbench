# ADAMN — Product Vision

**ADAMN — Sovereign Industrial Agentic AI Workbench.** A local-first, on-premise
multimodal agentic AI platform for industrial engineering, manufacturing,
operations, maintenance, and incident investigation. Industrial data stays
under organizational control; inference runs on local Ollama models. Nothing in
ADAMN issues physical equipment commands — all recommendations are advisory and
subject to human review (HITL approvals module).

## Reference study

Primary reference inspected 2026-12-09:
https://sovereign-ai-workbench-peach.vercel.app/ (18-module IA, login-gated in
part; landing + module nav inspected). The reference is a frontend demonstration:
its headline metrics (480 embeddings, risk score 98.4, "AIR-GAPPED 100%") are
fabricated display values. ADAMN deliberately does **not** reproduce fabricated
metrics; every number in ADAMN comes from a live DB/Ollama/OS probe or is
labeled synthetic/demo.

## Module mapping (reference → ADAMN tab)

| Reference module | ADAMN realization |
|---|---|
| Executive Dashboard | Operations Center (live `/dashboard/summary`) |
| AI Workbench | Chat (SSE agent, citations, artifacts, sessions) |
| Knowledge Base & Docs | Knowledge Hub (collections = workspaces) |
| Document Intelligence | Knowledge Hub ingestion pipeline (async jobs, chunk inspector, reindex) |
| Data Analysis | Data & Telemetry (`/analytics/profile` pandas backend + charts) |
| Vision Inspection | Vision & OCR Studio (`/knowledge/vision-inspect` + persisted history) |
| Predictive Maintenance | Asset Registry predictive-risk panel (telemetry history, trends) |
| AI Incident Investigation | Incident Investigation (persisted investigations + `.md` export) |
| Agent Workflows | Pipeline Inspector + bounded LangGraph agent |
| Industrial Use Cases | Folded into Operations Center quick actions (no dead page) |
| AI Sovereignty & Governance | Governance & Access (live posture, honest non-air-gap note) |
| AI Security & Firewall | Security & integrations (garak lab, optional integrations) |
| Audit Trail | Observability & Audit (admin) + dashboard recent audit |
| Model Manager | Model Manager (roles, installed, loaded/VRAM, load/unload) |
| Digital Factory Assets | Asset Registry (owner-scoped, telemetry) |
| System Observability | Observability & Audit + `/dashboard/summary` system counters |
| User Access & Auth | Login + TOTP 2FA + admin user management (Governance) |
| Workbench Settings | Governance settings section + Model Manager role assignment |

## Non-goals / honesty rules

- No "air-gapped 100%" claims: `STRICT_OFFLINE` is informational; host egress
  must be enforced and verified outside the app.
- No invented sensor readings, thresholds presented as standards, or ML
  validation claims. Predictive maintenance = documented rule thresholds +
  least-squares trends over stored readings. Demo fleet data is labeled
  `synthetic_demo` in the database and UI.
- Hypotheses from agents are advisory, evidence-cited, and sanitized by the
  citation guard; `citations_verified=false` is surfaced, not hidden.
