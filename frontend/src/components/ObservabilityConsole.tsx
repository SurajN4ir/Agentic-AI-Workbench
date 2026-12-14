import React, { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { HealthStatus, User } from '../types/auth'
import { Activity, Cpu, Database, HardDrive, RefreshCw, Search, Server, ShieldCheck } from 'lucide-react'

interface LifecycleData {
  gpu: {
    total_mb: number
    used_mb: number
    free_mb: number
    source: string
  }
  loaded_models: Array<{
    name: string
    size_bytes: number
    size_vram_bytes: number
    expires_at?: string
  }>
  active_inference: Record<string, number> | string[]
  single_heavy_model: boolean
}

interface AuditEventItem {
  id: string
  user_id: string | null
  event_type: string
  resource_type: string | null
  resource_id: string | null
  outcome: string
  summary: string | null
  created_at: string
}

interface ObservabilityConsoleProps {
  health: HealthStatus | null
  ready: HealthStatus | null
  currentUser: User
}

export const ObservabilityConsole: React.FC<ObservabilityConsoleProps> = ({
  health,
  ready,
  currentUser,
}) => {
  const [lifecycle, setLifecycle] = useState<LifecycleData | null>(null)
  const [audits, setAudits] = useState<AuditEventItem[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [eventFilter, setEventFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const token = api.getToken()
      const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {}
      const [lcRes, auditRes] = await Promise.all([
        fetch('/api/v1/models/lifecycle', { headers }),
        currentUser.role === 'admin'
          ? fetch('/api/v1/audit/events?limit=100', { headers })
          : Promise.resolve(null),
      ])
      if (lcRes.ok) {
        setLifecycle(await lcRes.json())
      }
      if (auditRes && auditRes.ok) {
        setAudits(await auditRes.json())
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed loading observability data')
    } finally {
      setLoading(false)
    }
  }, [currentUser.role])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const eventTypes = Array.from(new Set(audits.map((a) => a.event_type))).sort()
  const filteredAudits = audits.filter((a) => {
    if (eventFilter !== 'all' && a.event_type !== eventFilter) return false
    if (!searchQuery.trim()) return true
    const q = searchQuery.toLowerCase()
    return (
      a.event_type.toLowerCase().includes(q) ||
      (a.summary || '').toLowerCase().includes(q) ||
      (a.resource_type || '').toLowerCase().includes(q) ||
      a.outcome.toLowerCase().includes(q)
    )
  })

  const gpuTotal = lifecycle?.gpu?.total_mb ?? 0
  const gpuUsed = lifecycle?.gpu?.used_mb ?? 0
  const gpuPct = gpuTotal > 0 ? Math.min(100, Math.round((gpuUsed / gpuTotal) * 100)) : 0

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-white flex items-center gap-2">
              <Activity className="h-5 w-5 text-emerald-400" />
              System Observability &amp; Audit Trail
            </h2>
            <p className="mt-1 text-xs text-neutral-400">
              Live backend service health, GPU VRAM / loaded Ollama models, and immutable relational audit logs.
            </p>
          </div>
          <button
            onClick={() => void refresh()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-white/10 bg-[#202020] px-3 py-2 text-xs font-medium text-neutral-200 hover:bg-white/5 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh Telemetry
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-red-800/70 bg-red-950/40 px-4 py-3 text-xs text-red-300">
            {error}
          </div>
        )}

        {/* Service Status Cards */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>FastAPI Backend</span>
              <Server className="h-4 w-4 text-cyan-400" />
            </div>
            <div className={`mt-2 text-xl font-bold ${health?.status === 'ok' ? 'text-emerald-400' : 'text-amber-400'}`}>
              {health?.status === 'ok' ? 'ONLINE' : health?.status ?? 'CHECKING'}
            </div>
            <div className="mt-1 font-mono text-[11px] text-neutral-500">Loopback /health &amp; /ready probes</div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Relational &amp; Vector DB</span>
              <Database className="h-4 w-4 text-blue-400" />
            </div>
            <div className={`mt-2 text-xl font-bold ${ready?.database === 'ok' ? 'text-emerald-400' : 'text-amber-400'}`}>
              {ready?.database === 'ok' ? 'CONNECTED' : ready?.database ?? 'STANDBY'}
            </div>
            <div className="mt-1 font-mono text-[11px] text-neutral-500">SQLite / PostgreSQL + pgvector</div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Local Ollama Runtime</span>
              <Cpu className="h-4 w-4 text-purple-400" />
            </div>
            <div className={`mt-2 text-xl font-bold ${ready?.ollama === 'ok' ? 'text-emerald-400' : 'text-amber-400'}`}>
              {ready?.ollama === 'ok' ? 'ONLINE' : ready?.ollama ?? 'STANDBY'}
            </div>
            <div className="mt-1 font-mono text-[11px] text-neutral-500">
              {lifecycle ? `${lifecycle.loaded_models.length} model(s) currently loaded in VRAM` : 'Querying /api/ps...'}
            </div>
          </div>
        </section>

        {/* GPU VRAM & Loaded Models */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
                <HardDrive className="h-4 w-4 text-cyan-400" />
                GPU VRAM Telemetry
              </h3>
              <span className="font-mono text-[10px] text-neutral-400">
                source: {lifecycle?.gpu?.source ?? 'probing...'}
              </span>
            </div>
            {gpuTotal > 0 ? (
              <div className="space-y-2">
                <div className="flex justify-between font-mono text-xs text-neutral-300">
                  <span>Used: {gpuUsed} MB / {gpuTotal} MB</span>
                  <span className="text-cyan-300">{gpuPct}%</span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-black/50">
                  <div className="h-full rounded-full bg-cyan-400" style={{ width: `${gpuPct}%` }} />
                </div>
                <div className="font-mono text-[11px] text-neutral-500">
                  Free VRAM: {lifecycle?.gpu?.free_mb ?? 0} MB · Single heavy model mode: {lifecycle?.single_heavy_model ? 'ON' : 'OFF'}
                </div>
              </div>
            ) : (
              <p className="text-xs text-neutral-400">
                GPU VRAM telemetry unavailable on this host ({lifecycle?.gpu?.source || 'no nvidia-smi'}).
              </p>
            )}
          </div>

          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Cpu className="h-4 w-4 text-emerald-400" />
              Models Currently Loaded in Memory (/api/ps)
            </h3>
            {!lifecycle || lifecycle.loaded_models.length === 0 ? (
              <p className="text-xs text-neutral-400">No Ollama models are currently resident in VRAM/RAM.</p>
            ) : (
              <div className="space-y-2">
                {lifecycle.loaded_models.map((m) => (
                  <div key={m.name} className="flex items-center justify-between rounded-xl border border-white/10 bg-black/30 px-3 py-2 text-xs">
                    <span className="font-mono font-semibold text-white">{m.name}</span>
                    <span className="font-mono text-[11px] text-emerald-300">
                      VRAM: {Math.round((m.size_vram_bytes || 0) / (1024 * 1024))} MB
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        {/* Searchable Audit Trail */}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              Append-Only Security Audit Trail
            </h3>
            {currentUser.role === 'admin' && (
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-neutral-500" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Filter events..."
                    className="rounded-lg border border-white/10 bg-black/40 pl-8 pr-3 py-1.5 text-xs text-white focus:border-cyan-500/60 focus:outline-none"
                  />
                </div>
                <select
                  value={eventFilter}
                  onChange={(e) => setEventFilter(e.target.value)}
                  className="rounded-lg border border-white/10 bg-black/40 px-2.5 py-1.5 text-xs text-neutral-200"
                >
                  <option value="all">All event types</option>
                  {eventTypes.map((et) => (
                    <option key={et} value={et}>{et}</option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {currentUser.role !== 'admin' ? (
            <p className="text-xs text-neutral-400">
              Full audit log inspection requires <span className="font-mono text-amber-300">admin</span> role.
            </p>
          ) : filteredAudits.length === 0 ? (
            <p className="text-xs text-neutral-400">No matching audit events found.</p>
          ) : (
            <div className="overflow-x-auto max-h-[380px] overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-[#202020]">
                  <tr className="border-b border-white/10 text-[10px] uppercase tracking-wider text-neutral-500">
                    <th className="py-2 pr-3">Timestamp</th>
                    <th className="py-2 pr-3">Event Type</th>
                    <th className="py-2 pr-3">Outcome</th>
                    <th className="py-2 pr-3">Resource</th>
                    <th className="py-2">Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {filteredAudits.map((ev) => (
                    <tr key={ev.id} className="text-neutral-300">
                      <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-neutral-500">
                        {new Date(ev.created_at).toLocaleString()}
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
                      <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-neutral-400">
                        {ev.resource_type || '—'}
                      </td>
                      <td className="py-2 text-neutral-300">{ev.summary || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
