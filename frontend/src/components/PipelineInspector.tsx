import React, { useState } from 'react'
import { api } from '../api/client'
import type { CitationDetail, RouteDecision, ToolResultItem } from '../types/workbench'
import { ArrowRight, CheckCircle2, Cpu, GitBranch, Layers, Play, ShieldCheck, Wrench } from 'lucide-react'

interface RouteTestResult {
  role: string
  confidence: number
  method: string
  selected_model: string
  reasoning?: string | null
}

interface PipelineInspectorProps {
  lastRouteDecision: RouteDecision | null
  lastTools: ToolResultItem[]
  lastCitations: CitationDetail[]
}

export const PipelineInspector: React.FC<PipelineInspectorProps> = ({
  lastRouteDecision,
  lastTools,
  lastCitations,
}) => {
  const [testPrompt, setTestPrompt] = useState(
    'What is the over-speed trip limit for the TG-8500 steam turbine?'
  )
  const [testing, setTesting] = useState(false)
  const [routeResult, setRouteResult] = useState<RouteTestResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleTestRoute = async () => {
    if (!testPrompt.trim()) return
    setTesting(true)
    setError(null)
    try {
      const token = api.getToken()
      const res = await fetch('/api/v1/routing/route', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ prompt: testPrompt, role_override: 'auto' }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || `Route test failed (${res.status})`)
      setRouteResult(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Route test failed')
    } finally {
      setTesting(false)
    }
  }

  const graphNodes = [
    { name: 'route_node', desc: '3-Stage Waterfall Router (<15ms)' },
    { name: 'reason_node', desc: 'Local Ollama Role Inference' },
    { name: 'tool_node', desc: 'RBAC Tool Dispatch (Bounded <= 8)' },
    { name: 'synthesize_node', desc: 'Unit-Aware Citation Validator' },
  ]

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <GitBranch className="h-5 w-5 text-cyan-400" />
            Agent Pipeline &amp; Waterfall Router Inspector
          </h2>
          <p className="mt-1 text-xs text-neutral-400">
            Inspect the bounded LangGraph state machine, test live 3-stage waterfall routing, and review last-session tool &amp; citation traces.
          </p>
        </div>

        {/* LangGraph Architecture Flow */}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-300">
              Bounded LangGraph Execution Pipeline
            </h3>
            <span className="font-mono text-[10px] text-emerald-400">MAX_ITERATIONS = 8 (HARD CAP 15)</span>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {graphNodes.map((node, idx) => (
              <div key={node.name} className="relative rounded-xl border border-white/10 bg-black/30 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-semibold text-cyan-300">{node.name}</span>
                  {idx < graphNodes.length - 1 && (
                    <ArrowRight className="hidden lg:block h-3.5 w-3.5 text-neutral-500" />
                  )}
                </div>
                <p className="mt-1 text-[11px] text-neutral-400">{node.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Live Waterfall Router Tester */}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Layers className="h-4 w-4 text-cyan-400" />
            Live 3-Stage Waterfall Router Probe (`/api/v1/routing/route`)
          </h3>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              value={testPrompt}
              onChange={(e) => setTestPrompt(e.target.value)}
              placeholder="Enter any prompt to test how TaskRouter classifies it..."
              className="flex-1 rounded-xl border border-white/10 bg-black/40 px-3 py-2 text-xs text-white focus:border-cyan-500/60 focus:outline-none"
            />
            <button
              onClick={() => void handleTestRoute()}
              disabled={testing || !testPrompt.trim()}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {testing ? 'Routing...' : 'Test Route'}
            </button>
          </div>
          {error && <p className="text-xs text-red-400">{error}</p>}
          {routeResult && (
            <div className="grid grid-cols-2 gap-3 rounded-xl border border-cyan-900/50 bg-cyan-950/20 p-3 sm:grid-cols-4 text-xs">
              <div>
                <div className="text-[10px] text-neutral-500 uppercase">Selected Role</div>
                <div className="font-mono font-semibold text-cyan-300">{routeResult.role}</div>
              </div>
              <div>
                <div className="text-[10px] text-neutral-500 uppercase">Selected Model</div>
                <div className="font-mono font-semibold text-white truncate">{routeResult.selected_model}</div>
              </div>
              <div>
                <div className="text-[10px] text-neutral-500 uppercase">Method</div>
                <div className="font-mono text-emerald-300">{routeResult.method}</div>
              </div>
              <div>
                <div className="text-[10px] text-neutral-500 uppercase">Confidence</div>
                <div className="font-mono text-white">{(routeResult.confidence * 100).toFixed(0)}%</div>
              </div>
              {routeResult.reasoning && (
                <div className="col-span-full text-[11px] text-neutral-300 border-t border-white/10 pt-2">
                  {routeResult.reasoning}
                </div>
              )}
            </div>
          )}
        </section>

        {/* Last Chat Session Trace */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Wrench className="h-4 w-4 text-amber-400" />
              Last Session Tool Executions ({lastTools.length})
            </h3>
            {lastRouteDecision && (
              <div className="rounded-xl border border-white/10 bg-black/25 p-2.5 text-xs font-mono text-neutral-300">
                <Cpu className="inline h-3.5 w-3.5 mr-1.5 text-cyan-400" />
                Routed role: <span className="text-cyan-300">{lastRouteDecision.role}</span> · method:{' '}
                <span className="text-emerald-300">{lastRouteDecision.method}</span>
              </div>
            )}
            {lastTools.length === 0 ? (
              <p className="text-xs text-neutral-500">Run a query in AI Chat Workbench to inspect tool dispatches here.</p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {lastTools.map((t, i) => (
                  <div key={`${t.tool_name}-${i}`} className="rounded-xl border border-white/5 bg-black/25 p-2.5 text-xs">
                    <div className="flex items-center justify-between font-mono">
                      <span className="text-cyan-300">{t.tool_name}</span>
                      <span className={t.status === 'success' ? 'text-emerald-400' : 'text-red-400'}>{t.status}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              Last Session Citation Audit ({lastCitations.length})
            </h3>
            {lastCitations.length === 0 ? (
              <p className="text-xs text-neutral-500">No citation audit records from the current chat session yet.</p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {lastCitations.map((c, i) => (
                  <div key={i} className="rounded-xl border border-white/5 bg-black/25 p-2.5 text-xs">
                    <div className="flex items-center justify-between font-mono">
                      <span className="text-white truncate">{c.source_file}</span>
                      <span className={c.status === 'SUPPORTED' ? 'text-emerald-400' : 'text-amber-400'}>
                        <CheckCircle2 className="inline h-3 w-3 mr-1" />
                        {c.status}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-neutral-400">{c.reason}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  )
}
