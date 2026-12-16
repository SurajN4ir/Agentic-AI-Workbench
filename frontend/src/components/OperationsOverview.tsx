import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { HealthStatus, User } from '../types/auth'
import type { DocumentDetail } from '../types/knowledge'
import type { BenchmarkRunDetail } from '../types/benchmarks'
import {
  Activity,
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Cpu,
  Database,
  FileText,
  Lock,
  MessageSquare,
  ShieldCheck,
  Sparkles,
  Terminal,
  Upload,
} from 'lucide-react'

interface OperationsOverviewProps {
  health: HealthStatus | null
  ready: HealthStatus | null
  currentUser: User
  onNavigate: (
    tab:
      | 'overview'
      | 'workbench'
      | 'knowledge'
      | 'telemetry'
      | 'vision'
      | 'assets'
      | 'investigation'
      | 'pipeline'
      | 'sandbox'
      | 'models'
      | 'approvals'
      | 'benchmarks'
      | 'observability'
      | 'governance'
      | 'integrations'
  ) => void
  onLaunchPrompt: (prompt: string) => void
  onOpenDeliverableModal: () => void
}

export const OperationsOverview: React.FC<OperationsOverviewProps> = ({
  health,
  ready,
  currentUser,
  onNavigate,
  onLaunchPrompt,
  onOpenDeliverableModal,
}) => {
  const [docs, setDocs] = useState<DocumentDetail[]>([])
  const [collectionCount, setCollectionCount] = useState<number>(0)
  const [latestBenchmark, setLatestBenchmark] = useState<BenchmarkRunDetail | null>(null)
  const [installedModels, setInstalledModels] = useState<string[]>([])
  const [auditEvents, setAuditEvents] = useState<
    Array<{ id: string; event_type: string; resource_type: string | null; outcome: string; summary: string | null; created_at: string }>
  >([])
  const [loadingStats, setLoadingStats] = useState(true)
  const [summary, setSummary] = useState<any>(null)

  useEffect(() => {
    api.dashboardSummary().then(setSummary).catch(() => {})
  }, [])

  useEffect(() => {
    let active = true
    const load = async () => {
      try {
        const token = api.getToken()
        const modelsPromise = token
          ? fetch('/api/v1/agent/models', { headers: { Authorization: `Bearer ${token}` } })
              .then((r) => (r.ok ? r.json() : null))
              .catch(() => null)
          : Promise.resolve(null)
        const auditPromise =
          token && currentUser.role === 'admin'
            ? fetch('/api/v1/audit/events?limit=8', { headers: { Authorization: `Bearer ${token}` } })
                .then((r) => (r.ok ? r.json() : []))
                .catch(() => [])
            : Promise.resolve([])

        const [docList, colList, bench, modelCfg, audits] = await Promise.all([
          api.listKnowledgeDocuments().catch(() => []),
          api.listCollections().catch(() => []),
          api.getLatestBenchmark().catch(() => null),
          modelsPromise,
          auditPromise,
        ])
        if (!active) return
        setDocs(docList)
        setCollectionCount(colList.length)
        setLatestBenchmark(bench)
        if (modelCfg && Array.isArray(modelCfg.installed_models)) {
          setInstalledModels(modelCfg.installed_models)
        }
        if (Array.isArray(audits)) {
          setAuditEvents(audits)
        }
      } finally {
        if (active) setLoadingStats(false)
      }
    }
    void load()
    return () => {
      active = false
    }
  }, [])

  const totalChunks = docs.reduce((sum, d) => sum + (d.total_chunks || 0), 0)
  const apiOnline = health?.status === 'ok'
  const dbOnline = ready?.database === 'ok'
  const ollamaOnline = ready?.ollama === 'ok'

  const dockerOk = summary?.docker_sandbox?.startsWith('available')
  const subsystemNodes = [
    { label: 'LOCAL LLM', status: ollamaOnline ? 'ONLINE' : 'STANDBY', ok: ollamaOnline, sub: summary?.ollama?.installed_models ? `${summary.ollama.installed_models.length} installed` : '127.0.0.1:11434' },
    { label: 'FASTAPI CORE', status: apiOnline ? 'ONLINE' : 'CHECKING', ok: apiOnline, sub: window.location.host || 'local' },
    { label: 'DATABASE', status: dbOnline ? 'ONLINE' : 'STANDBY', ok: dbOnline, sub: summary?.scope ?? 'SQLite / pgvector' },
    { label: 'CPU / RAM', status: summary?.system?.cpu_percent !== undefined ? `${summary.system.cpu_percent}% CPU` : '—', ok: summary?.system?.cpu_percent !== undefined, sub: summary?.system?.ram_percent !== undefined ? `${summary.system.ram_percent}% RAM` : 'psutil' },
    { label: 'DOCKER SANDBOX', status: dockerOk ? 'DAEMON UP' : 'CHECK', ok: dockerOk, sub: summary?.docker_sandbox ?? 'probing…' },
  ]

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Hero Banner */}
        <section className="relative overflow-hidden rounded-2xl border border-white/10 bg-gradient-to-br from-[#1f242d] via-[#1b1f26] to-[#16181d] p-6 shadow-xl">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                <Lock className="h-3 w-3" />
                Sovereign Mode · Local Processing Only
              </div>
              <h2 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
                Operations Center
              </h2>
              <p className="max-w-2xl text-sm text-neutral-300">
                Signed in as <span className="font-semibold text-white">{currentUser.username}</span> ({currentUser.role}).
                Review connected services and resource usage here.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                onClick={() => onNavigate('workbench')}
                className="inline-flex items-center gap-2 rounded-xl bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400"
              >
                <Sparkles className="h-4 w-4" />
                Open Chat Workbench
              </button>
              <button
                onClick={() => onNavigate('knowledge')}
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-white/10"
              >
                <Upload className="h-4 w-4 text-emerald-400" />
                Upload Dataset / Docs
              </button>
            </div>
          </div>

          {/* 5-Node Live Subsystem Strip */}
          <div className="mt-6 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
            {subsystemNodes.map((node) => (
              <div
                key={node.label}
                className="flex items-center justify-between rounded-xl border border-white/10 bg-black/30 px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-neutral-400">
                    {node.label}
                  </div>
                  <div className="truncate font-mono text-[11px] text-neutral-300">{node.sub}</div>
                </div>
                <span
                  className={`ml-2 shrink-0 rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                    node.ok
                      ? 'border border-emerald-700/60 bg-emerald-950/60 text-emerald-300'
                      : 'border border-amber-700/60 bg-amber-950/60 text-amber-300'
                  }`}
                >
                  {node.status}
                </span>
              </div>
            ))}
          </div>
        </section>

        {/* Live Telemetry KPI Grid */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Knowledge Hub Corpus</span>
              <BookOpen className="h-4 w-4 text-cyan-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-white">
              {loadingStats ? '...' : `${docs.length} Docs`}
            </div>
            <div className="mt-1 font-mono text-[11px] text-neutral-400">
              {totalChunks} indexed vector chunks · {collectionCount} collections
            </div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Local Ollama Models</span>
              <Cpu className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-white">
              {ollamaOnline ? `${installedModels.length} Ready` : 'Offline'}
            </div>
            <div className="mt-1 font-mono text-[11px] text-emerald-400">
              Loopback 127.0.0.1:11434 · 0 cloud calls
            </div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Latest Evaluation Score</span>
              <Award className="h-4 w-4 text-purple-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-white">
              {latestBenchmark ? `${Math.round(latestBenchmark.accuracy_percentage)}% Pass` : 'Ready'}
            </div>
            <div className="mt-1 font-mono text-[11px] text-neutral-400">
              {latestBenchmark
                ? `${latestBenchmark.passed_cases}/${latestBenchmark.total_cases} scenarios verified`
                : 'Open Evaluations to run suite'}
            </div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Security & Governance</span>
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-emerald-400">
              {summary ? (summary.pending_approvals ? `${summary.pending_approvals} Pending` : 'RBAC Active') : '...'}
            </div>
            <div className="mt-1 font-mono text-[11px] text-neutral-400">
              GPU: {summary?.gpu?.used_mb ?? '—'} / {summary?.gpu?.total_mb ?? '—'} MB ({summary?.gpu?.source ?? 'probe'})
            </div>
            <div className="mt-1 font-mono text-[11px] text-neutral-400">
              Assets: {summary?.assets?.total ?? '—'} · Investigations: {summary?.investigations ?? '—'} · Pending approvals: {summary?.pending_approvals ?? '—'}
            </div>
          </div>
        </section>

        {/* Quick Actions + Live Local Model Fleet */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <section className="space-y-3 lg:col-span-2">
            <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-neutral-300">
              <Activity className="h-4 w-4 text-cyan-400" />
              Workbench Modules
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <button
                onClick={() => onNavigate('workbench')}
                className="group flex flex-col justify-between rounded-2xl border border-white/10 bg-[#202020] p-4 text-left transition hover:border-cyan-500/40 hover:bg-[#252830]"
              >
                <div>
                  <MessageSquare className="h-5 w-5 text-cyan-400" />
                  <h4 className="mt-2.5 text-sm font-semibold text-white group-hover:text-cyan-300">
                    AI Chat & Grounded RAG
                  </h4>
                  <p className="mt-1 text-xs leading-relaxed text-neutral-400">
                    Ask questions across your uploaded documents, attach files directly, and verify citations.
                  </p>
                </div>
                <div className="mt-3 flex items-center gap-1 text-xs font-medium text-cyan-400">
                  Open Chat <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                </div>
              </button>

              <button
                onClick={() => onNavigate('knowledge')}
                className="group flex flex-col justify-between rounded-2xl border border-white/10 bg-[#202020] p-4 text-left transition hover:border-cyan-500/40 hover:bg-[#252830]"
              >
                <div>
                  <BookOpen className="h-5 w-5 text-emerald-400" />
                  <h4 className="mt-2.5 text-sm font-semibold text-white group-hover:text-cyan-300">
                    Knowledge Hub & Ingestion
                  </h4>
                  <p className="mt-1 text-xs leading-relaxed text-neutral-400">
                    Upload PDFs, DOCX, XLSX, CSV, TXT, or images; manage collections and inspect vector chunks.
                  </p>
                </div>
                <div className="mt-3 flex items-center gap-1 text-xs font-medium text-cyan-400">
                  Manage Documents <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                </div>
              </button>

              <button
                onClick={() => onNavigate('sandbox')}
                className="group flex flex-col justify-between rounded-2xl border border-white/10 bg-[#202020] p-4 text-left transition hover:border-cyan-500/40 hover:bg-[#252830]"
              >
                <div>
                  <Terminal className="h-5 w-5 text-amber-400" />
                  <h4 className="mt-2.5 text-sm font-semibold text-white group-hover:text-cyan-300">
                    Calculations
                  </h4>
                  <p className="mt-1 text-xs leading-relaxed text-neutral-400">
                    Evaluate formulas or solve equations using SymPy.
                  </p>
                </div>
                <div className="mt-3 flex items-center gap-1 text-xs font-medium text-cyan-400">
                  Open calculator <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                </div>
              </button>

              <button
                onClick={() => {
                  onNavigate('workbench')
                  onOpenDeliverableModal()
                }}
                className="group flex flex-col justify-between rounded-2xl border border-white/10 bg-[#202020] p-4 text-left transition hover:border-cyan-500/40 hover:bg-[#252830]"
              >
                <div>
                  <FileText className="h-5 w-5 text-purple-400" />
                  <h4 className="mt-2.5 text-sm font-semibold text-white group-hover:text-cyan-300">
                    Create Deliverable (.docx / .xlsx / .pptx / .pdf)
                  </h4>
                  <p className="mt-1 text-xs leading-relaxed text-neutral-400">
                    Generate downloadable enterprise reports and spreadsheets inside your session workspace.
                  </p>
                </div>
                <div className="mt-3 flex items-center gap-1 text-xs font-medium text-cyan-400">
                  Generate File <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                </div>
              </button>
            </div>
          </section>

          {/* Live Installed Local Models (from Ollama) */}
          <section className="space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-neutral-300">
              <Database className="h-4 w-4 text-emerald-400" />
              Installed Ollama Models
            </h3>
            <div className="space-y-2 rounded-2xl border border-white/10 bg-[#202020] p-4">
              {installedModels.length === 0 ? (
                <div className="rounded-xl border border-dashed border-white/10 bg-black/20 p-3 text-xs text-neutral-400">
                  {ollamaOnline ? 'No models reported by Ollama.' : 'Ollama is offline or unreachable.'}
                </div>
              ) : (
                installedModels.map((modelName) => (
                  <div
                    key={modelName}
                    className="flex items-center justify-between rounded-xl border border-white/5 bg-black/25 px-3 py-2.5"
                  >
                    <span className="truncate font-mono text-xs font-semibold text-white">{modelName}</span>
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                  </div>
                ))
              )}
              <div className="pt-2 text-[11px] text-neutral-500">
                Queried live from <code className="text-neutral-300">127.0.0.1:11434/api/tags</code>.
              </div>
            </div>
          </section>
        </div>

        {/* Recent Security Audit Trail (Admin) */}
        {currentUser.role === 'admin' && auditEvents.length > 0 && (
          <section className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                Recent Security Audit Trail
              </h3>
              <span className="rounded-full border border-white/10 bg-black/30 px-2.5 py-0.5 font-mono text-[10px] text-neutral-400">
                APPEND-ONLY DB LOG
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-white/10 text-[10px] uppercase tracking-wider text-neutral-500">
                    <th className="py-2 pr-3">Time</th>
                    <th className="py-2 pr-3">Event</th>
                    <th className="py-2 pr-3">Outcome</th>
                    <th className="py-2">Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {auditEvents.map((ev) => (
                    <tr key={ev.id} className="text-neutral-300">
                      <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-neutral-500">
                        {new Date(ev.created_at).toLocaleTimeString()}
                      </td>
                      <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-cyan-300">
                        {ev.event_type}
                      </td>
                      <td className="whitespace-nowrap py-2 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                            ev.outcome === 'success' || ev.outcome === 'completed'
                              ? 'bg-emerald-950/60 text-emerald-300 border border-emerald-800/60'
                              : 'bg-amber-950/60 text-amber-300 border border-amber-800/60'
                          }`}
                        >
                          {ev.outcome}
                        </span>
                      </td>
                      <td className="py-2 text-neutral-400">{ev.summary || ev.resource_type || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Indexed Documents Quick Preview */}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <FileText className="h-4 w-4 text-cyan-400" />
              Indexed Knowledge Hub Documents
            </h3>
            <div className="flex gap-2">
              <button
                onClick={() => onNavigate('knowledge')}
                className="rounded-lg border border-white/10 px-3 py-1 text-xs text-neutral-300 hover:bg-white/5"
              >
                Open Knowledge Hub
              </button>
              <button
                onClick={() => onNavigate('benchmarks')}
                className="rounded-lg border border-white/10 px-3 py-1 text-xs text-neutral-300 hover:bg-white/5"
              >
                View Evaluations
              </button>
            </div>
          </div>
          {docs.length === 0 ? (
            <div className="flex items-center justify-between rounded-xl border border-dashed border-white/10 bg-black/20 p-4 text-xs text-neutral-400">
              <span>No documents indexed yet. Upload a PDF, DOCX, XLSX, CSV, or TXT file in the Knowledge Hub.</span>
              <button
                onClick={() => onNavigate('knowledge')}
                className="rounded-lg bg-white/10 px-3 py-1.5 text-white hover:bg-white/15"
              >
                Upload Document
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {docs.slice(0, 6).map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between rounded-xl border border-white/5 bg-black/25 px-3 py-2.5 text-xs"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <FileText className="h-4 w-4 shrink-0 text-cyan-400" />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-neutral-100">{doc.filename}</div>
                      <div className="text-[10px] text-neutral-400">
                        {doc.total_chunks} chunks · {doc.collection_id}
                      </div>
                    </div>
                  </div>
                  <button
                    onClick={() =>
                      onLaunchPrompt(`Summarize the key findings and thresholds in '${doc.filename}' with citations.`)
                    }
                    className="ml-2 shrink-0 rounded-md border border-cyan-800/60 bg-cyan-950/40 px-2 py-1 text-[10px] font-medium text-cyan-300 hover:bg-cyan-900/50"
                  >
                    Query AI
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
