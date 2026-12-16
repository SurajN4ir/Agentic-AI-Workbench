import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { CitationDetail } from '../types/workbench'
import type { IndustrialAssetItem } from './AssetRegistry'
import { AlertCircle, CheckCircle2, Download, FileSearch, History, Play, ShieldCheck, Sparkles } from 'lucide-react'

interface SearchHit {
  filename: string
  page_number: number | null
  content: string
  similarity: number
}

// Only compare a single explicit observation with a matching, attributed limit.
function compareTemperature(asset: string, symptom: string, hits: SearchHit[]) {
  const readings = [...symptom.matchAll(/\b((?:bearing|oil|motor|winding) temperature) (?:reached|is|was|at|measured at) (-?\d{1,4}(?:\.\d{1,3})?)\s*°?C\b/gi)]
  if (!asset.trim() || readings.length !== 1 || symptom.match(/-?\d+(?:\.\d+)?\s*°?[CFK]\b/gi)?.length !== 1) return ''
  const [, quantity, reading] = readings[0]
  const limits = hits.flatMap(hit => hit.content.split(/\r?\n|(?<=\.)\s+/).flatMap(sentence => {
    const m = sentence.trim().match(/^(?:pump |asset |unit )?([\w-]+) ((?:bearing|oil|motor|winding) temperature) (?:limit is|must not exceed|limit:)\s+(-?\d{1,4}(?:\.\d{1,3})?)\s*°?C\b/i)
    return m && m[1].toLowerCase() === asset.trim().toLowerCase() && m[2].toLowerCase() === quantity.toLowerCase()
      ? [{limit: m[3], source: hit.filename, sentence: sentence.trim()}] : []
  }))
  if (!limits.length || limits.some(item => Number(item.limit) !== Number(limits[0].limit))) return ''
  const {limit, source, sentence} = limits[0]
  const delta = Math.round(Number(reading) * 1000) - Math.round(Number(limit) * 1000)
  const comparison = delta === 0 ? 'at the limit' : `${Math.abs(delta) / 1000} C ${delta > 0 ? "above" : "below"} the limit`
  return [
    'Calculated comparison of the reported reading with the retrieved limit',
    `${quantity} of ${reading} C is ${comparison} (${reading} - ${limit} = ${delta / 1000} C).`,
    `Source: ${source} — ${sentence}`,
    'Confirm the operating conditions and cause with a supervisor before acting.',
    '',
  ].join('\n')
}

interface InvestigationResult {
  sessionId: string
  citations: CitationDetail[]
  assetCode: string
  symptom: string
  evidenceHits: SearchHit[]
  analysis: string
  citationsVerified: boolean | null
  modelUsed: string
  durationMs: number
  steps: Array<{ label: string; status: 'done' | 'warn'; detail: string }>
}

interface IncidentInvestigationProps {
  initialAsset?: IndustrialAssetItem | null
  onSubmitApproval: (target: string, action: string, evidence: string, session: string, citations: CitationDetail[]) => void
  onOpenWorkbench: (prompt: string) => void
}

export const IncidentInvestigation: React.FC<IncidentInvestigationProps> = ({
  initialAsset,
  onSubmitApproval,
  onOpenWorkbench,
}) => {
  const [assets, setAssets] = useState<IndustrialAssetItem[]>([])
  const [assetCode, setAssetCode] = useState(initialAsset?.asset_code || 'TG-8500')
  const [symptom, setSymptom] = useState(
    initialAsset
      ? `Investigate ${initialAsset.name} (${initialAsset.asset_code}): temp=${initialAsset.temperature_c ?? 'N/A'}°C, vibration=${initialAsset.vibration_mms ?? 'N/A'} mm/s, pressure=${initialAsset.pressure_psi ?? 'N/A'} psi.`
      : 'Bearing temperature rising to 94.5 deg C and vibration at 8.2 mm/s RMS under load.'
  )
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<InvestigationResult | null>(null)
  const [savedId, setSavedId] = useState<string | null>(null)
  const [history, setHistory] = useState<any[]>([])
  const [saveNote, setSaveNote] = useState<string | null>(null)

  const loadHistory = async () => {
    try { setHistory(await api.listInvestigations()) } catch { /* history is best-effort */ }
  }
  useEffect(() => { void loadHistory() }, [])

  const exportReport = async (id: string, fmt: 'md' | 'docx' | 'pdf' = 'md') => {
    try {
      const blob = fmt === 'md' ? await api.exportInvestigationMd(id) : await api.exportInvestigation(id, fmt)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url; a.download = `investigation_${id.slice(0, 8)}.${fmt}`; a.click()
      URL.revokeObjectURL(url)
    } catch (e) { setError(e instanceof Error ? e.message : 'Export failed') }
  }

  useEffect(() => {
    const token = api.getToken()
    fetch('/api/v1/assets', { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      .then((r) => (r.ok ? r.json() : []))
      .then((rows) => {
        if (Array.isArray(rows)) setAssets(rows)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (initialAsset) {
      setAssetCode(initialAsset.asset_code)
      setSymptom(
        `Investigate ${initialAsset.name} (${initialAsset.asset_code}): temp=${initialAsset.temperature_c ?? 'N/A'}°C, vibration=${initialAsset.vibration_mms ?? 'N/A'} mm/s, pressure=${initialAsset.pressure_psi ?? 'N/A'} psi.`
      )
    }
  }, [initialAsset])

  const runInvestigation = async () => {
    if (!symptom.trim()) return
    setRunning(true)
    setResult(null)
    setSavedId(null)
    setSaveNote(null)
    setError(null)
    const t0 = performance.now()
    const steps: InvestigationResult['steps'] = []

    try {
      const token = api.getToken()
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      }

      // 1. Hybrid RAG retrieval
      const searchRes = await fetch('/api/v1/knowledge/search', {
        method: 'POST',
        headers,
        body: JSON.stringify({ query: `${assetCode} ${symptom}`, top_k: 4 }),
      })
      if (!searchRes.ok) throw new Error(`Evidence search failed (HTTP ${searchRes.status}). Retry the investigation.`)
      const searchData = await searchRes.json()
      const hits: SearchHit[] = Array.isArray(searchData.results) ? searchData.results : []
      steps.push({
        label: '1. Hybrid RAG Retrieval',
        status: hits.length > 0 ? 'done' : 'warn',
        detail: `Retrieved ${hits.length} evidence chunk(s) from Knowledge Hub.`,
      })

      // 2. Bounded Agent Root-Cause Analysis
      const agentPrompt =
        `Perform a structured root-cause incident investigation for asset '${assetCode}'.\n` +
        `Observed symptom: ${symptom}\n` +
        `Use Knowledge Hub search to verify operating limits and cite exact sources. ` +
        `Provide: (1) Ranked Root-Cause Hypotheses, (2) Threshold Comparison, (3) Recommended Corrective Action.`;

      const agentRes = await fetch('/api/v1/agent/run', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          prompt: agentPrompt,
          investigation_only: true,
          session_id: `inv_${Date.now().toString(36)}`,
          role_override: 'reasoning',
        }),
      })
      const agentData = await agentRes.json()
      if (!agentRes.ok) throw new Error(agentData.detail || `Agent error (${agentRes.status})`)
      if (agentData.status !== 'completed' || !agentData.response?.trim()) {
        throw new Error('The agent did not complete the investigation. Check the local model and retry.')
      }
      const verified = agentData.citations_verified === true && agentData.citation_details?.some(
        (citation: { status: string }) => citation.status === 'SUPPORTED'
      ) === true

      const failures = (agentData.tool_results ?? [])
        .filter((tool: { status: string }) => tool.status === 'error')
        .map((tool: { tool_name: string }) => tool.tool_name)
      const warning = failures.length ? `Tool errors (${failures.join(', ')}). Verify the analysis manually.` : ''
      steps.push({
        label: '2. LangGraph Agent Synthesis',
        status: warning || agentData.evidence_fallback_used ? 'warn' : 'done',
        detail: `Model: ${agentData.model_used || 'local'} · Tool calls: ${agentData.tool_calls_count ?? 0}`,
      })
      steps.push({
        label: '3. Unit-Aware Citation Guard',
        status: verified ? 'done' : 'warn',
        detail:
          verified
            ? 'Source citations matched retrieved evidence. Review the conclusions.'
            : 'Some claims flagged or ungrounded; review evidence carefully.',
      })

      const comparison = compareTemperature(assetCode, symptom, hits)
      const analysis = [
        comparison, warning,
        !verified || warning
          ? 'Root cause undetermined. Model conclusions withheld pending evidence review.'
          : agentData.evidence_fallback_used
            ? 'Evidence excerpt only. The model analysis could not be verified.'
            : 'Agent response. Confirm hypotheses independently.',
        verified && !warning ? agentData.response : '',
      ].filter(Boolean).join('\n')
      const resObj: InvestigationResult = {
        sessionId: agentData.session_id,
        citations: agentData.citation_details ?? [],
        assetCode,
        symptom,
        evidenceHits: hits,
        analysis,
        citationsVerified: verified,
        modelUsed: agentData.model_used || 'local',
        durationMs: Math.round(performance.now() - t0),
        steps,
      }
      setResult(resObj)
      setSavedId(null); setSaveNote(null)
      // Keep unsupported claims out of saved reports and approval requests.
      try {
        const saved = await api.createInvestigation({
          asset_code: assetCode, symptom, evidence: hits,
          analysis, citations_verified: verified,
          model_used: agentData.model_used || 'local', session_id: agentData.session_id,
        })
        setSavedId(saved.id)
        setSaveNote(`Saved as investigation ${saved.id.slice(0, 8)} — exportable as a Markdown report.`)
        void loadHistory()
      } catch (e) {
        setSavedId(null)
        setSaveNote(`Run completed but persistence failed: ${e instanceof Error ? e.message : String(e)}`)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Investigation failed')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <FileSearch className="h-5 w-5 text-cyan-400" />
            AI Incident Investigation
          </h2>
          <p className="mt-1 text-xs text-neutral-400">
            Execute a real multi-step root-cause analysis combining Hybrid RAG evidence retrieval, bounded LangGraph reasoning, and citation verification.
          </p>
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-red-800/70 bg-red-950/40 px-4 py-3 text-xs text-red-300">
            {error}
          </div>
        )}

        <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div>
              <label htmlFor="inv-asset-code" className="block text-[11px] font-medium text-neutral-400 mb-1">Target Asset Code</label>
              <input
                id="inv-asset-code"
                list="registered-assets-list"
                value={assetCode}
                onChange={(e) => setAssetCode(e.target.value)}
                className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-2 text-xs font-mono text-white"
              />
              <datalist id="registered-assets-list">
                {assets.map((a) => (
                  <option key={a.id} value={a.asset_code}>{a.name}</option>
                ))}
              </datalist>
            </div>
            <div className="md:col-span-2">
              <label htmlFor="inv-symptom" className="block text-[11px] font-medium text-neutral-400 mb-1">Observed Anomaly / Symptom</label>
              <input
                id="inv-symptom"
                value={symptom}
                onChange={(e) => setSymptom(e.target.value)}
                className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-2 text-xs text-white"
              />
            </div>
          </div>
          <div className="flex justify-end">
            <button
              onClick={() => void runInvestigation()}
              disabled={running || !symptom.trim()}
              className="inline-flex items-center gap-2 rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? 'Running Investigation...' : 'Execute Root-Cause Investigation'}
            </button>
          </div>
        </div>

        {result && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
                    <Sparkles className="h-4 w-4 text-cyan-400" />
                    Root-Cause Synthesis ({result.assetCode})
                  </h3>
                  <div className="flex items-center gap-2 font-mono text-[10px]">
                    <span className="rounded bg-black/40 border border-white/10 px-2 py-0.5 text-neutral-300">
                      {result.modelUsed} · {result.durationMs} ms
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 ${
                        result.citationsVerified
                          ? 'bg-emerald-950/60 text-emerald-300 border border-emerald-800/60'
                          : 'bg-amber-950/60 text-amber-300 border border-amber-800/60'
                      }`}
                    >
                      {result.citationsVerified ? 'CITATIONS VERIFIED' : 'REVIEW EVIDENCE'}
                    </span>
                  </div>
                </div>
                <div className="whitespace-pre-wrap text-xs leading-relaxed text-neutral-200 rounded-xl border border-white/5 bg-black/25 p-4">
                  {result.analysis}
                </div>
                {saveNote && <p className="text-[11px] text-neutral-400">{saveNote}</p>}
                <div className="flex flex-wrap gap-2">
                  {savedId && (
                    <>
                      <button onClick={() => void exportReport(savedId)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-600/50 bg-emerald-950/40 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-900/50">
                        <Download className="h-3.5 w-3.5" /> Export .md
                      </button>
                      <button onClick={() => void exportReport(savedId, 'docx')}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-600/50 bg-emerald-950/40 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-900/50">
                        <Download className="h-3.5 w-3.5" /> Export .docx
                      </button>
                      <button onClick={() => void exportReport(savedId, 'pdf')}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-600/50 bg-emerald-950/40 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-900/50">
                        <Download className="h-3.5 w-3.5" /> Export .pdf
                      </button>
                    </>
                  )}
                  <button
                    onClick={() =>
                      onSubmitApproval(
                        result.assetCode,
                        `Incident corrective action for ${result.assetCode}`,
                        result.analysis.slice(0, 1200),
                        result.sessionId,
                        result.citations
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-amber-600/50 bg-amber-950/40 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-900/50"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" /> Submit for HITL Approval
                  </button>
                  <button
                    onClick={() => onOpenWorkbench(`Follow up on ${result.assetCode} investigation: ${result.symptom}`)}
                    className="rounded-lg border border-white/10 px-3 py-1.5 text-xs text-neutral-300 hover:bg-white/5"
                  >
                    Continue in Chat Workbench
                  </button>
                </div>
              </div>
            </div>

            <div className="space-y-4">
              <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-400">
                  Execution Timeline
                </h3>
                <div className="space-y-2.5">
                  {result.steps.map((s) => (
                    <div key={s.label} className="rounded-xl border border-white/5 bg-black/25 p-2.5 text-xs">
                      <div className="flex items-center gap-1.5 font-semibold text-white">
                        {s.status === 'done' ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                        ) : (
                          <AlertCircle className="h-3.5 w-3.5 text-amber-400" />
                        )}
                        {s.label}
                      </div>
                      <p className="mt-1 text-[11px] text-neutral-400">{s.detail}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-400">
                  Retrieved Manual Evidence ({result.evidenceHits.length})
                </h3>
                {result.evidenceHits.length === 0 ? (
                  <p className="text-xs text-neutral-500">No matching chunks found in Knowledge Hub.</p>
                ) : (
                  result.evidenceHits.map((hit, idx) => (
                    <div key={idx} className="rounded-xl border border-white/5 bg-black/25 p-2.5 text-[11px]">
                      <div className="font-mono text-cyan-300 truncate">
                        {hit.filename} {hit.page_number ? `· p.${hit.page_number}` : ''}
                      </div>
                      <p className="mt-1 line-clamp-3 text-neutral-400">{hit.content}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-400 flex items-center gap-2"><History className="h-4 w-4 text-cyan-400" /> Saved Investigations ({history.length})</h3>
          {history.length === 0 ? <p className="text-xs text-neutral-500">No saved investigations yet. Run one above — it persists with its evidence and agent analysis.</p> : history.map((h) => (
            <div key={h.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/5 bg-black/25 px-3 py-2 text-[11px]">
              <span className="text-neutral-300"><span className="font-mono text-cyan-300">{h.asset_code}</span> · {h.status} · {new Date(h.created_at).toLocaleString()} · citations: {h.citations_verified === null ? 'n/a' : String(h.citations_verified)}</span>
              <span className="flex gap-1">
                <button onClick={() => void exportReport(h.id, 'md')} className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2 py-1 text-neutral-200 hover:bg-white/5"><Download className="h-3 w-3" /> .md</button>
                <button onClick={() => void exportReport(h.id, 'docx')} className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2 py-1 text-neutral-200 hover:bg-white/5"><Download className="h-3 w-3" /> .docx</button>
                <button onClick={() => void exportReport(h.id, 'pdf')} className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2 py-1 text-neutral-200 hover:bg-white/5"><Download className="h-3 w-3" /> .pdf</button>
              </span>
            </div>
          ))}
        </section>
      </div>
    </div>
  )
}
