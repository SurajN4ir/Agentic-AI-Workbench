import React, { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { User } from '../types/auth'
import { CheckCircle2, Cpu, Eye, Layers, RefreshCw, Terminal, Wrench } from 'lucide-react'

interface RoleModelConfig {
  tag: string
  label?: string
  context_window?: number
  supports_thinking?: boolean
  supports_vision?: boolean
  supports_tools?: boolean
}

interface ModelManagerProps {
  currentUser: User
}

export const ModelManager: React.FC<ModelManagerProps> = ({ currentUser }) => {
  const [roleConfigs, setRoleConfigs] = useState<Record<string, RoleModelConfig>>({})
  const [installedModels, setInstalledModels] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [busyRole, setBusyRole] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [status, setStatus] = useState<any>(null)
  const [unloading, setUnloading] = useState<string | null>(null)

  const loadStatus = useCallback(async () => {
    try { setStatus(await api.modelStatus()) } catch { /* status is best-effort */ }
  }, [])

  const handleUnload = async (model: string) => {
    setUnloading(model); setError(null); setNotice(null)
    try { await api.unloadModel(model); setNotice(`Unloaded '${model}'.`); await loadStatus() }
    catch (e) { setError(e instanceof Error ? e.message : 'Unload failed') } finally { setUnloading(null) }
  }

  const loadModels = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const token = api.getToken()
      const res = await fetch('/api/v1/agent/models', {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (!res.ok) throw new Error(`Failed to fetch models (${res.status})`)
      const data = await res.json()
      setRoleConfigs(data.models || {})
      setInstalledModels(Array.isArray(data.installed_models) ? data.installed_models : [])
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load model registry')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadModels()
    void loadStatus()
  }, [loadModels, loadStatus])

  const handleAssign = async (role: string, modelTag: string) => {
    setBusyRole(role)
    setError(null)
    setNotice(null)
    try {
      const token = api.getToken()
      const res = await fetch('/api/v1/routing/models/assign', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ role, model_tag: modelTag }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || `Failed assigning model (${res.status})`)
      setRoleConfigs(data.models || {})
      setNotice(`Updated '${role}' role to '${modelTag}'.`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to reassign model')
    } finally {
      setBusyRole(null)
    }
  }

  const assignedTags = new Set(Object.values(roleConfigs).map((m) => m.tag))

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-white flex items-center gap-2">
              <Cpu className="h-5 w-5 text-cyan-400" />
              Local Model Manager
            </h2>
            <p className="mt-1 text-xs text-neutral-400">
              Manage active open-weight Ollama models per workbench role (127.0.0.1:11434).
            </p>
          </div>
          <button
            onClick={() => void loadModels()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-white/10 bg-[#202020] px-3 py-2 text-xs font-medium text-neutral-200 hover:bg-white/5 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh Ollama Models
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-red-800/70 bg-red-950/40 px-4 py-3 text-xs text-red-300">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-xl border border-emerald-800/70 bg-emerald-950/40 px-4 py-3 text-xs text-emerald-300">
            {notice}
          </div>
        )}

        {/* Live loaded models + GPU (real Ollama /api/ps probe) */}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-400">Loaded in VRAM now ({status?.loaded_models?.length ?? '…'}) — GPU {status?.gpu?.used_mb ?? '—'} / {status?.gpu?.total_mb ?? '—'} MB ({status?.gpu?.source ?? 'probe'})</h3>
          {status?.loaded_models?.length ? status.loaded_models.map((m: any) => (
            <div key={m.name} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/5 bg-black/25 px-3 py-2 text-xs">
              <span className="font-mono text-white">{m.name} <span className="text-neutral-500">VRAM {(m.size_vram_bytes / 1048576).toFixed(0)} MB</span></span>
              {currentUser.role === 'admin' && (
                <button disabled={unloading === m.name} onClick={() => void handleUnload(m.name)} className="rounded-lg border border-red-800/60 bg-red-950/40 px-2.5 py-1 text-red-300 hover:bg-red-900/50 disabled:opacity-50">{unloading === m.name ? 'Unloading…' : 'Unload'}</button>
              )}
            </div>
          )) : <p className="text-xs text-neutral-500">No models currently loaded (Ollama loads on demand) or Ollama unreachable.</p>}
          <p className="text-[11px] text-neutral-500">Single-heavy-model policy: {String(status?.single_heavy_model ?? '—')} · VRAM budget {status?.vram_budget_mb ?? '—'} MB · Active inference: {JSON.stringify(status?.active_inference ?? {})}</p>
        </section>

        {/* Role Assignments */}
        <section className="space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-400">
            Configured Role Assignments ({Object.keys(roleConfigs).length})
          </h3>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {Object.entries(roleConfigs).map(([role, cfg]) => (
              <div key={role} className="rounded-2xl border border-white/10 bg-[#202020] p-4 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="rounded-md border border-cyan-800/60 bg-cyan-950/40 px-2 py-0.5 font-mono text-[11px] font-semibold uppercase text-cyan-300">
                      {role}
                    </span>
                    <span className="font-mono text-[11px] text-neutral-400">
                      ctx: {(cfg.context_window ?? 8192).toLocaleString()}
                    </span>
                  </div>
                  <div className="mt-3 font-mono text-sm font-semibold text-white truncate">{cfg.tag}</div>
                  <div className="mt-2 flex flex-wrap gap-1.5 text-[10px] font-mono">
                    {cfg.supports_vision && (
                      <span className="inline-flex items-center gap-1 rounded bg-purple-950/60 border border-purple-800/60 px-1.5 py-0.5 text-purple-300">
                        <Eye className="h-3 w-3" /> Vision
                      </span>
                    )}
                    {cfg.supports_tools && (
                      <span className="inline-flex items-center gap-1 rounded bg-emerald-950/60 border border-emerald-800/60 px-1.5 py-0.5 text-emerald-300">
                        <Wrench className="h-3 w-3" /> Tools
                      </span>
                    )}
                    {cfg.supports_thinking && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-950/60 border border-amber-800/60 px-1.5 py-0.5 text-amber-300">
                        <Layers className="h-3 w-3" /> Thinking
                      </span>
                    )}
                  </div>
                </div>

                {currentUser.role === 'admin' && installedModels.length > 0 && (
                  <div className="mt-4 pt-3 border-t border-white/10">
                    <label className="block text-[10px] uppercase tracking-wider text-neutral-500 mb-1">
                      Reassign Active Model
                    </label>
                    <select
                      value={cfg.tag}
                      disabled={busyRole === role}
                      onChange={(e) => void handleAssign(role, e.target.value)}
                      className="w-full rounded-lg border border-white/10 bg-black/40 px-2.5 py-1.5 font-mono text-xs text-neutral-100"
                    >
                      {!installedModels.includes(cfg.tag) && (
                        <option value={cfg.tag}>{cfg.tag} (configured)</option>
                      )}
                      {installedModels.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        {/* Installed Ollama Models Inventory */}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Terminal className="h-4 w-4 text-emerald-400" />
              Installed Local Ollama Models ({installedModels.length})
            </h3>
            <span className="font-mono text-[10px] text-neutral-500">127.0.0.1:11434/api/tags</span>
          </div>
          {installedModels.length === 0 ? (
            <p className="text-xs text-neutral-400">No models returned by local Ollama daemon.</p>
          ) : (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {installedModels.map((tag) => {
                const isActive = assignedTags.has(tag)
                return (
                  <div
                    key={tag}
                    className="flex items-center justify-between rounded-xl border border-white/10 bg-black/25 px-3 py-2.5"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <CheckCircle2 className={`h-4 w-4 shrink-0 ${isActive ? 'text-emerald-400' : 'text-neutral-500'}`} />
                      <span className="truncate font-mono text-xs text-white">{tag}</span>
                    </div>
                    <span
                      className={`ml-2 shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] ${
                        isActive
                          ? 'bg-emerald-950/60 text-emerald-300 border border-emerald-800/60'
                          : 'bg-neutral-800 text-neutral-400'
                      }`}
                    >
                      {isActive ? 'ACTIVE' : 'AVAILABLE'}
                    </span>
                  </div>
                )
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
