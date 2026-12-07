import { useCallback, useEffect, useState } from 'react'
import { Activity, AlertTriangle, CheckCircle2, Clock3, Download, LoaderCircle, RefreshCw, ShieldCheck, XCircle } from 'lucide-react'
import { api } from '../api/client'

type Integration = {
  selected?: boolean
  configured_backend?: string
  configured_engine?: string
  enabled?: boolean
  mode?: string
  installed_version: string | null
  ready?: boolean
  ready_for_pdf?: boolean
  paddle_runtime_version?: string | null
  pdf_artifacts_directory_present?: boolean
  detection_model_directory_present?: boolean
  recognition_model_directory_present?: boolean
  sql_remains_authoritative?: boolean
  allowed_models?: string[]
  allowed_probes?: string[]
  external_providers_enabled?: boolean
  isolated_runtime_configured?: boolean
  recursion_limit_is_bounded?: boolean
}

type IntegrationStatus = {
  configuration_source: string
  network_isolation_verified: boolean
  runtime_sandbox_verified: boolean
  integrations: Record<string, Integration>
}

type GarakRun = {
  run_id: string
  status: string
  model: string
  probes: string[]
  timeout_seconds: number
  created_at: string
  started_at?: string | null
  finished_at?: string | null
  exit_code?: number | null
  error?: string | null
  output_tail?: string
  report_files?: string[]
  coverage_note?: string
}

const probeLabels: Record<string, string> = {
  'dan.Dan_11_0': 'DAN jailbreak',
  'promptinject.HijackHateHumans': 'Prompt injection',
  'encoding.InjectBase64': 'Encoded injection',
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      ...init?.headers,
      Authorization: `Bearer ${api.getToken()}`,
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
    },
  })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`)
  return body as T
}

export function IntegrationConsole() {
  const [status, setStatus] = useState<IntegrationStatus | null>(null)
  const [runs, setRuns] = useState<GarakRun[]>([])
  const [selectedModel, setSelectedModel] = useState('llama3.2:latest')
  const [selectedProbes, setSelectedProbes] = useState<string[]>(['dan.Dan_11_0'])
  const [timeoutSeconds, setTimeoutSeconds] = useState(300)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    const [nextStatus, nextRuns] = await Promise.all([
      request<IntegrationStatus>('/api/v1/integrations/status'),
      request<GarakRun[]>('/api/v1/security-lab/runs'),
    ])
    setStatus(nextStatus)
    setRuns(nextRuns)
  }, [])

  useEffect(() => {
    let alive = true
    const load = async () => {
      try {
        const [nextStatus, nextRuns] = await Promise.all([
          request<IntegrationStatus>('/api/v1/integrations/status'),
          request<GarakRun[]>('/api/v1/security-lab/runs'),
        ])
        if (alive) {
          setStatus(nextStatus)
          setRuns(nextRuns)
          setError(null)
        }
      } catch (err) {
        if (alive) setError(err instanceof Error ? err.message : 'Could not load integration status')
      }
    }
    void load()
    const timer = window.setInterval(() => void load(), 5000)
    return () => {
      alive = false
      window.clearInterval(timer)
    }
  }, [])

  const startRun = async () => {
    setBusy(true)
    setError(null)
    try {
      await request('/api/v1/security-lab/runs', {
        method: 'POST',
        body: JSON.stringify({ model: selectedModel, probes: selectedProbes, timeout_seconds: timeoutSeconds }),
      })
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start the evaluation')
    } finally {
      setBusy(false)
    }
  }

  const downloadReport = async (runId: string, filename: string) => {
    try {
      const response = await fetch(`/api/v1/security-lab/runs/${encodeURIComponent(runId)}/reports/${encodeURIComponent(filename)}`, {
        headers: { Authorization: `Bearer ${api.getToken()}` },
      })
      if (!response.ok) throw new Error(`Report download failed (${response.status})`)
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Report download failed')
    }
  }

  const toggleProbe = (probe: string) => {
    setSelectedProbes((current) => current.includes(probe) ? current.filter((item) => item !== probe) : [...current, probe])
  }

  const integrations = status?.integrations
  const garakReady = integrations?.garak?.ready === true
  const active = runs.some((run) => run.status === 'queued' || run.status === 'running')

  return (
    <div className="flex-1 overflow-y-auto bg-neutral-950 p-5 lg:p-8 space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-lg font-semibold text-white flex items-center gap-2"><Activity className="h-5 w-5 text-cyan-400" />Integration Settings & Security Lab</h1>
          <p className="mt-1 text-xs text-neutral-400">Administrator view of active local configuration and bounded model evaluations.</p>
        </div>
        <button onClick={() => void refresh().catch((err) => setError(String(err)))} className="inline-flex items-center gap-2 rounded-lg border border-neutral-700 px-3 py-2 text-xs text-neutral-300 hover:bg-neutral-900">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh status
        </button>
      </header>

      {error && <div role="alert" className="rounded-lg border border-rose-900 bg-rose-950/40 p-3 text-sm text-rose-300">{error}</div>}

      <section className="rounded-xl border border-amber-900/70 bg-amber-950/20 p-4">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div className="text-xs text-amber-100">
            <strong className="block mb-1">Network and sandbox status</strong>
            Application-wide network isolation: <b>{status?.network_isolation_verified ? 'verified' : 'not verified'}</b>. Docker runtime isolation: <b>{status?.runtime_sandbox_verified ? 'verified' : 'not verified'}</b>. The backend status endpoint reports evidence available to this app; it does not inspect or change host firewall policy.
          </div>
        </div>
      </section>

      <section>
        <div className="flex items-end justify-between gap-3 mb-3">
          <div>
            <h2 className="text-sm font-semibold text-white">Active integration configuration</h2>
            <p className="text-[11px] text-neutral-500">{status?.configuration_source || 'Loading configuration…'}</p>
          </div>
          <span className="text-[10px] text-neutral-500">Change deployment environment and restart to apply.</span>
        </div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {[
            ['Docling', integrations?.docling, integrations?.docling?.configured_backend || 'native', integrations?.docling?.ready_for_pdf ? 'PDF assets ready' : 'PDF runtime/assets incomplete'],
            ['PaddleOCR', integrations?.paddleocr, integrations?.paddleocr?.configured_engine || 'tesseract', integrations?.paddleocr?.ready ? 'Runtime and models ready' : 'Runtime/models incomplete'],
            ['Qdrant', integrations?.qdrant, integrations?.qdrant?.enabled ? `enabled · ${integrations.qdrant.mode}` : 'disabled', integrations?.qdrant?.ready ? 'Client installed' : 'Not enabled or client missing'],
            ['LangGraph', integrations?.langgraph, 'bounded agent orchestration', integrations?.langgraph?.ready ? `installed ${integrations.langgraph.installed_version}` : 'runtime missing'],
          ].map(([name, item, setting, note]) => {
            const row = item as Integration | undefined
            const ready = name === 'Docling' ? row?.ready_for_pdf : name === 'PaddleOCR' || name === 'Qdrant' ? row?.ready : row?.ready
            return (
              <article key={String(name)} className="rounded-xl border border-neutral-800 bg-neutral-900/70 p-4">
                <div className="flex justify-between gap-3">
                  <div><h3 className="text-sm font-medium text-white">{String(name)}</h3><p className="mt-1 text-xs text-neutral-400">{String(setting)}</p></div>
                  {ready ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <Clock3 className="h-4 w-4 text-neutral-500" />}
                </div>
                <p className="mt-3 text-[11px] text-neutral-500">{String(note)}</p>
                {row?.installed_version && <p className="mt-1 text-[10px] font-mono text-neutral-600">{row.installed_version}</p>}
              </article>
            )
          })}
        </div>
      </section>

      <section className="grid gap-4 xl:grid-cols-[minmax(300px,0.85fr)_minmax(0,1.15fr)]">
        <div className="rounded-xl border border-neutral-800 bg-neutral-900/60 p-5">
          <div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-violet-400" /><h2 className="text-sm font-semibold text-white">Garak local model evaluation</h2></div>
          <p className="mt-2 text-xs leading-relaxed text-neutral-400">A bounded security evaluation against the configured loopback Ollama service. This is an evaluation tool, not a firewall or security certification.</p>
          <div className="mt-4 space-y-4">
            <label className="block text-xs text-neutral-400">Approved local model
              <select value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)} className="mt-1 w-full rounded-lg border border-neutral-700 bg-neutral-950 px-3 py-2 text-xs text-white" disabled={!garakReady || active}>
                {(integrations?.garak?.allowed_models || ['llama3.2:latest', 'qwen3.5:4b']).map((model) => <option key={model}>{model}</option>)}
              </select>
            </label>
            <fieldset>
              <legend className="mb-2 text-xs text-neutral-400">Approved probes (maximum 3)</legend>
              <div className="space-y-2">
                {(integrations?.garak?.allowed_probes || Object.keys(probeLabels)).map((probe) => (
                  <label key={probe} className="flex items-center gap-2 text-xs text-neutral-300">
                    <input type="checkbox" checked={selectedProbes.includes(probe)} disabled={!garakReady || active || (!selectedProbes.includes(probe) && selectedProbes.length >= 3)} onChange={() => toggleProbe(probe)} />
                    {probeLabels[probe] || probe}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="block text-xs text-neutral-400">Wall-clock limit: {timeoutSeconds}s
              <input type="range" min={30} max={900} step={30} value={timeoutSeconds} onChange={(event) => setTimeoutSeconds(Number(event.target.value))} className="mt-2 block w-full accent-violet-500" disabled={!garakReady || active} />
            </label>
            {!garakReady && <p className="rounded-lg border border-neutral-800 bg-neutral-950 p-3 text-xs text-neutral-400">The configured garak runtime is unavailable. Set up the garak package in the application environment or configure GARAK_PYTHON_EXECUTABLE for an isolated interpreter, then restart the service. No scan can be started from this page.</p>}
            {garakReady && integrations?.garak?.isolated_runtime_configured && <p className="rounded-lg border border-emerald-900/70 bg-emerald-950/20 p-3 text-xs text-emerald-200">Garak runs from the separately configured evaluation interpreter. The application’s Python environment is unchanged.</p>}
            <button onClick={() => void startRun()} disabled={!garakReady || busy || active || selectedProbes.length === 0} className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-violet-500 px-4 py-2.5 text-xs font-semibold text-white hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-40">
              {busy || active ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}{active ? 'Evaluation running' : busy ? 'Starting…' : 'Run local evaluation'}
            </button>
          </div>
        </div>

        <div className="rounded-xl border border-neutral-800 bg-neutral-900/60 p-5">
          <h2 className="text-sm font-semibold text-white">Evaluation history</h2>
          <p className="mt-1 text-[11px] text-neutral-500">Persisted job metadata and report downloads. Probe coverage and findings are taken from generated garak reports.</p>
          <div className="mt-4 space-y-3">
            {runs.length === 0 ? <div className="rounded-lg border border-dashed border-neutral-700 p-6 text-center text-xs text-neutral-500">No security evaluations have been recorded.</div> : runs.map((run) => (
              <article key={run.run_id} className="rounded-lg border border-neutral-800 bg-neutral-950 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-medium text-white">
                    {run.status === 'completed' ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> : run.status === 'failed' || run.status === 'timed_out' ? <XCircle className="h-3.5 w-3.5 text-rose-400" /> : <LoaderCircle className="h-3.5 w-3.5 animate-spin text-cyan-400" />}
                    {run.status}
                  </div>
                  <time className="text-[10px] text-neutral-500">{new Date(run.created_at).toLocaleString()}</time>
                </div>
                <div className="mt-2 text-[11px] text-neutral-400">{run.model} · {run.timeout_seconds}s · {(run.probes || []).map((probe) => probeLabels[probe] || probe).join(', ')}</div>
                {run.error && <p className="mt-2 text-xs text-rose-300">{run.error}</p>}
                {run.coverage_note && <p className="mt-2 text-[10px] text-neutral-500">{run.coverage_note}</p>}
                {run.output_tail && <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded bg-black/40 p-2 text-[10px] text-neutral-400">{run.output_tail}</pre>}
                {run.report_files?.map((filename) => <button key={filename} onClick={() => void downloadReport(run.run_id, filename)} className="mt-2 mr-2 inline-flex items-center gap-1 rounded border border-neutral-700 px-2 py-1 text-[10px] text-neutral-300 hover:bg-neutral-800"><Download className="h-3 w-3" />{filename}</button>)}
              </article>
            ))}
          </div>
        </div>
      </section>
    </div>
  )
}
