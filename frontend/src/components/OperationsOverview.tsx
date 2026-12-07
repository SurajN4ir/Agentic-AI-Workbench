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
  ShieldCheck,
  Sparkles,
  Terminal,
  Zap,
} from 'lucide-react'

interface OperationsOverviewProps {
  health: HealthStatus | null
  ready: HealthStatus | null
  currentUser: User
  onNavigate: (tab: 'overview' | 'workbench' | 'knowledge' | 'sandbox' | 'benchmarks' | 'integrations') => void
  onLaunchPrompt: (prompt: string) => void
  onOpenDeliverableModal: () => void
}

const LOCAL_MODELS = [
  {
    name: 'llama3.2:latest',
    role: 'Primary Reasoning & Agent Loop',
    size: '2.0 GB',
    backend: 'Ollama CUDA / GPU',
    active: true,
  },
  {
    name: 'qwen3.5:4b',
    role: 'Multimodal Vision & OCR Engine',
    size: '3.4 GB',
    backend: 'Ollama Local',
    active: true,
  },
  {
    name: 'qwen3:8b',
    role: 'Code Synthesis & Technical Analysis',
    size: '5.2 GB',
    backend: 'Ollama Local',
    active: true,
  },
  {
    name: 'all-minilm:l6-v2',
    role: 'Dense Vector Embeddings (RAG)',
    size: '45 MB',
    backend: 'pgvector / RRF',
    active: true,
  },
]

const INDUSTRIAL_WORKFLOWS = [
  {
    id: 'rag-vibration',
    badge: 'GROUNDED RAG',
    badgeColor: 'text-emerald-300 border-emerald-800/80 bg-emerald-950/50',
    title: 'Turbine Vibration & Lubrication Check',
    description: 'Query indexed plant specifications with strict citation verification and source chunk inspection.',
    prompt:
      'According to our uploaded turbine operating specification, what is the continuous alarm threshold for bearing housing vibration and what are the lubrication intervals? Cite the exact source.',
  },
  {
    id: 'retrieval-guard',
    badge: 'ANTI-HALLUCINATION',
    badgeColor: 'text-amber-300 border-amber-800/80 bg-amber-950/50',
    title: 'Test Retrieval Guard Refusal',
    description: 'Verify that out-of-domain queries are flagged when no supporting knowledge chunks exist.',
    prompt:
      'What are the warp-core plasma injector pressure limits for the Starship Enterprise NX-01? Only answer using verified Knowledge Hub documents.',
  },
  {
    id: 'sympy-calc',
    badge: 'DETERMINISTIC MATH',
    badgeColor: 'text-cyan-300 border-cyan-800/80 bg-cyan-950/50',
    title: 'Engineering Calculus & Telemetry Audit',
    description: 'Route mathematical derivations to the AST SymPy solver instead of error-prone LLM mental math.',
    prompt:
      'Compute the derivative of sin(x)*exp(x) with respect to x using the deterministic math_eval tool and explain its physical damping interpretation.',
  },
  {
    id: 'deliverable',
    badge: 'OOXML REPORT',
    badgeColor: 'text-purple-300 border-purple-800/80 bg-purple-950/50',
    title: 'Generate Executive Engineering Report',
    description: 'Synthesize a formatted Word (.docx), Excel (.xlsx), PowerPoint (.pptx), or PDF deliverable.',
    prompt: '__OPEN_DELIVERABLE__',
  },
]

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
  const [loadingStats, setLoadingStats] = useState(true)

  useEffect(() => {
    let active = true
    const load = async () => {
      try {
        const [docList, colList, bench] = await Promise.all([
          api.listKnowledgeDocuments().catch(() => []),
          api.listCollections().catch(() => []),
          api.getLatestBenchmark().catch(() => null),
        ])
        if (!active) return
        setDocs(docList)
        setCollectionCount(colList.length)
        setLatestBenchmark(bench)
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

  const subsystemNodes = [
    { label: 'LOCAL LLM', status: ollamaOnline ? 'ONLINE' : 'STANDBY', ok: ollamaOnline, sub: '127.0.0.1:11434' },
    { label: 'FASTAPI CORE', status: apiOnline ? 'ONLINE' : 'CHECKING', ok: apiOnline, sub: '127.0.0.1:8000' },
    { label: 'VECTOR DB', status: dbOnline ? 'ONLINE' : 'STANDBY', ok: dbOnline, sub: 'pgvector + BM25' },
    { label: 'AGENT ENGINE', status: 'BOUNDED', ok: true, sub: 'LangGraph ReAct' },
    { label: 'DOCKER SANDBOX', status: 'ISOLATED', ok: true, sub: 'network_mode=none' },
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
                Enterprise Industrial Operations Center
              </h2>
              <p className="max-w-2xl text-sm text-neutral-300">
                Welcome back, <span className="font-semibold text-white">{currentUser.username}</span>. All LLM inference,
                hybrid vector retrieval, AST math evaluation, and Docker code execution run strictly on-premise.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                onClick={() => onNavigate('workbench')}
                className="inline-flex items-center gap-2 rounded-xl bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400"
              >
                <Sparkles className="h-4 w-4" />
                Launch AI Workbench
              </button>
              <button
                onClick={() => onNavigate('sandbox')}
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-white/10"
              >
                <Terminal className="h-4 w-4 text-emerald-400" />
                Open Docker Sandbox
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
              <span>Local Inference Engine</span>
              <Cpu className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-white">
              {ollamaOnline ? 'Ollama GPU' : 'Standby'}
            </div>
            <div className="mt-1 font-mono text-[11px] text-emerald-400">
              4 open-weight models · 0 cloud egress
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
                : 'Run DeepEval & security suite'}
            </div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Security & Governance</span>
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-emerald-400">ENFORCED</div>
            <div className="mt-1 font-mono text-[11px] text-neutral-400">
              JWT RBAC ({currentUser.role.toUpperCase()}) · Citation Guard
            </div>
          </div>
        </section>

        {/* Cross-Module Workflows + Local Model Fleet */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Quick Industrial Demo Workflows (2/3 width) */}
          <section className="space-y-3 lg:col-span-2">
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-neutral-300">
                <Zap className="h-4 w-4 text-cyan-400" />
                1-Click Industrial Demo Workflows
              </h3>
              <button
                onClick={() => onNavigate('knowledge')}
                className="text-xs text-cyan-400 hover:underline"
              >
                Manage Documents →
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {INDUSTRIAL_WORKFLOWS.map((wf) => (
                <button
                  key={wf.id}
                  onClick={() => {
                    if (wf.prompt === '__OPEN_DELIVERABLE__') {
                      onNavigate('workbench')
                      onOpenDeliverableModal()
                    } else {
                      onLaunchPrompt(wf.prompt)
                    }
                  }}
                  className="group flex flex-col justify-between rounded-2xl border border-white/10 bg-[#202020] p-4 text-left transition hover:border-cyan-500/40 hover:bg-[#252830]"
                >
                  <div>
                    <span
                      className={`inline-block rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${wf.badgeColor}`}
                    >
                      {wf.badge}
                    </span>
                    <h4 className="mt-2.5 text-sm font-semibold text-white group-hover:text-cyan-300">
                      {wf.title}
                    </h4>
                    <p className="mt-1 text-xs leading-relaxed text-neutral-400">{wf.description}</p>
                  </div>
                  <div className="mt-3 flex items-center gap-1 text-xs font-medium text-cyan-400">
                    Run workflow <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                  </div>
                </button>
              ))}
            </div>
          </section>

          {/* Local Model Fleet (1/3 width) */}
          <section className="space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-neutral-300">
              <Database className="h-4 w-4 text-emerald-400" />
              On-Premise Model Fleet
            </h3>
            <div className="space-y-2.5 rounded-2xl border border-white/10 bg-[#202020] p-4">
              {LOCAL_MODELS.map((m) => (
                <div
                  key={m.name}
                  className="flex items-center justify-between rounded-xl border border-white/5 bg-black/25 px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="truncate font-mono text-xs font-semibold text-white">{m.name}</span>
                      <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-neutral-300">
                        {m.size}
                      </span>
                    </div>
                    <div className="mt-0.5 truncate text-[11px] text-neutral-400">{m.role}</div>
                  </div>
                  <CheckCircle2
                    className={`h-4 w-4 shrink-0 ${ollamaOnline ? 'text-emerald-400' : 'text-neutral-500'}`}
                  />
                </div>
              ))}
              <div className="pt-2 text-[11px] text-neutral-500">
                All models execute strictly over loopback (<code className="text-neutral-300">127.0.0.1:11434</code>).
              </div>
            </div>
          </section>
        </div>

        {/* Indexed Documents Quick Preview */}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Activity className="h-4 w-4 text-emerald-400" />
              Recent Knowledge Hub Documents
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
              <span>No documents indexed yet. Upload a PDF, DOCX, XLSX, or TXT file in the Knowledge Hub.</span>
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
