import React, { useRef, useState } from 'react'
import { api } from '../api/client'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  FileSpreadsheet,
  Sparkles,
  Upload,
} from 'lucide-react'

import { DatasetChart, metrics, type Profile, type ChartView } from './DatasetChart'

interface TelemetryAnalyzerProps {
  onSendToAI: (prompt: string) => void
  profile: Profile | null
  onProfile: (profile: Profile | null) => void
  view: ChartView
  change: (view:ChartView)=>void
  report: ()=>void
  busy: boolean
  setBusy: (busy:boolean)=>void
  status: string | null
  setStatus: (text:string|null)=>void
}

export const TelemetryAnalyzer: React.FC<TelemetryAnalyzerProps> = ({
  onSendToAI,profile,onProfile,view,change,report,busy,setBusy,status:uploadStatus,setStatus:setUploadStatus
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const [profileError, setProfileError] = useState<string | null>(null)
  const table = profile && {...profile.preview, filename:profile.filename}
  const channels = profile ? metrics(profile) : []
  const thresholdPct = view.threshold

  const handleFilePick = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file || busy) return
    onProfile(null)
    setProfileError(null)
    setBusy(true)
    setUploadStatus('Reading dataset...')
    try {
      const data = await api.profileDataset(file)
      onProfile(data)
      setUploadStatus('Indexing in Knowledge Hub...')
      try {
        const res = await api.uploadDocument(file, 'telemetry')
        setUploadStatus(`Loaded ${data.rows} rows & indexed '${file.name}' into Knowledge Hub (${res.total_chunks ?? 0} chunks).`)
      } catch {
        setUploadStatus('Profile only. Knowledge Hub indexing failed. Retry before citing this dataset.')
      }
    } catch (error) {
      setProfileError(error instanceof Error ? error.message : 'Could not read dataset')
      setUploadStatus(null)
    } finally {
      setBusy(false)
    }
  }

  const handleAnalyzeWithAI = () => {
    if (!table || channels.length === 0) return
    const summaryLines = channels.map(
      (c) =>
        `- ${c.name}: min=${c.min.toFixed(2)}, mean=${c.mean.toFixed(2)}, max=${c.max.toFixed(2)}, std=${c.std.toFixed(2)}`
    )
    onSendToAI(
      `Analyze the already-computed telemetry summary for '${table.filename}' (${table.rows.length} preview rows). Use only the supplied values; do not recalculate them or call code_sandbox. Describe the peaks as observations. If you need an operating limit to judge risk, search the Knowledge Hub using a non-empty query with the dataset and property; if no limit is retrieved, state that risk cannot be classified.\n${summaryLines.join('\n')}`
    )
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Header */}
        <section className="flex flex-col gap-4 rounded-2xl border border-white/10 bg-[#202020] p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-700/60 bg-emerald-950/50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
              <Activity className="h-3 w-3" /> DATA WORKSPACE
            </div>
            <h2 className="mt-2 text-xl font-bold text-white">Data & Telemetry Analysis</h2>
            <p className="mt-1 text-xs text-neutral-400">
              Explore a CSV or the first sheet of an Excel workbook. Select a metric and export your view.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => void handleFilePick(e)}
              className="hidden"
            />
            <button
              disabled={busy} onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-2 rounded-xl bg-amber-300 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-amber-200"
            >
              <Upload className="h-4 w-4" />
              Upload CSV or XLSX
            </button>
            {channels.length > 0 && (
              <button
                disabled={busy} onClick={handleAnalyzeWithAI}
                className="inline-flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-4 py-2.5 text-sm font-medium text-emerald-200 transition hover:bg-emerald-500/25"
              >
                <Sparkles className="h-4 w-4" />
                Analyze with Local AI
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </section>

        {uploadStatus && (
          <div className="rounded-xl border border-cyan-800/60 bg-cyan-950/30 px-4 py-2.5 text-xs text-cyan-200">
            {uploadStatus}
          </div>
        )}

        {profileError && (
          <div className="rounded-xl border border-red-800/70 bg-red-950/40 px-4 py-3 text-xs text-red-300">Backend profiling failed: {profileError}</div>
        )}

        {profile && <DatasetChart profile={profile} view={view} change={change} report={report}/>}
        {profile && (
          <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2"><BarChart3 className="h-4 w-4 text-emerald-400" /> Backend Profiling — {profile.filename} ({profile.rows} rows × {profile.columns_count} cols, {profile.duplicate_rows} duplicate rows)</h3>
              <p className="mt-0.5 text-[11px] text-neutral-500">{profile.method}</p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono text-[11px]">
                <thead><tr className="border-b border-white/10 text-neutral-400">
                  {['Column','Type','Missing','Mean','Median','Std','Trend','IQR outliers','|z|>3'].map((h) => <th key={h} className="px-2 py-1.5">{h}</th>)}
                </tr></thead>
                <tbody>
                  {profile.columns.map((c: any) => (
                    <tr key={c.name} className="border-b border-white/5 text-neutral-300">
                      <td className="px-2 py-1.5 text-white">{c.name}</td><td className="px-2 py-1.5">{c.dtype}</td>
                      <td className="px-2 py-1.5">{c.missing_count} ({c.missing_pct}%)</td>
                      <td className="px-2 py-1.5">{c.is_numeric ? c.mean.toFixed(2) : '—'}</td>
                      <td className="px-2 py-1.5">{c.is_numeric ? c.median.toFixed(2) : '—'}</td>
                      <td className="px-2 py-1.5">{c.is_numeric ? c.std.toFixed(2) : '—'}</td>
                      <td className="px-2 py-1.5">{c.is_numeric ? `${c.trend_direction} (${c.trend_slope_per_row?.toFixed(4)}/row)` : '—'}</td>
                      <td className="px-2 py-1.5">{c.is_numeric ? c.iqr_outliers : '—'}</td>
                      <td className="px-2 py-1.5">{c.is_numeric ? c.zscore_anomalies_gt3 : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {profile.top_correlations?.length > 0 && (
              <p className="text-[11px] text-neutral-400">Top correlations: {profile.top_correlations.slice(0, 3).map((c: any) => `${c.a}↔${c.b} r=${c.pearson_r}`).join(' · ')}</p>
            )}
          </section>
        )}

        {!table ? (
          <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/15 bg-[#202020] p-12 text-center">
            <FileSpreadsheet className="h-10 w-10 text-cyan-400" />
            <h3 className="mt-4 text-base font-semibold text-white">No dataset loaded yet</h3>
            <p className="mt-1.5 max-w-md text-xs text-neutral-400">
              Click <strong>Upload CSV or XLSX</strong> to load your real sensor or engineering CSV file. Numeric columns are automatically charted and indexed into Knowledge Hub.
            </p>
            <button
              disabled={busy} onClick={() => fileInputRef.current?.click()}
              className="mt-5 rounded-xl border border-white/15 bg-white/5 px-4 py-2 text-xs font-medium text-white hover:bg-white/10"
            >
              Select dataset
            </button>
          </div>
        ) : (
          <>
            {/* Channel Summary Cards */}
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {channels.map((ch) => {
                const span = ch.max - ch.min || 1
                const spikes = ch.values.filter((v) => ((v - ch.min) / span) * 100 >= thresholdPct).length
                return (
                  <div key={ch.name} className="rounded-2xl border border-white/10 bg-[#202020] p-4">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xs font-semibold text-white">{ch.name}</span>
                      {spikes > 0 ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-amber-700/60 bg-amber-950/50 px-2 py-0.5 font-mono text-[10px] text-amber-300">
                          <AlertTriangle className="h-3 w-3" /> {spikes} peak{spikes === 1 ? '' : 's'}
                        </span>
                      ) : (
                        <span className="rounded-full border border-emerald-700/60 bg-emerald-950/50 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
                          NOMINAL
                        </span>
                      )}
                    </div>
                    <div className="mt-3 grid grid-cols-2 gap-2 font-mono text-xs">
                      <div className="rounded-lg bg-black/25 p-2">
                        <div className="text-[10px] text-neutral-500">MEAN</div>
                        <div className="text-neutral-100">{ch.mean.toFixed(2)}</div>
                      </div>
                      <div className="rounded-lg bg-black/25 p-2">
                        <div className="text-[10px] text-neutral-500">PEAK (MAX)</div>
                        <div className="text-cyan-300">{ch.max.toFixed(2)}</div>
                      </div>
                      <div className="rounded-lg bg-black/25 p-2">
                        <div className="text-[10px] text-neutral-500">MIN</div>
                        <div className="text-neutral-300">{ch.min.toFixed(2)}</div>
                      </div>
                      <div className="rounded-lg bg-black/25 p-2">
                        <div className="text-[10px] text-neutral-500">STD DEV</div>
                        <div className="text-neutral-300">{ch.std.toFixed(2)}</div>
                      </div>
                    </div>
                  </div>
                )
              })}
            </section>

            {/* Raw Table Preview */}
            <section className="rounded-2xl border border-white/10 bg-[#202020] p-4">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-neutral-400">
                Data Preview (First 10 Rows)
              </h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead>
                    <tr className="border-b border-white/10 text-neutral-400">
                      {table.headers.map((h, i) => (
                        <th key={i} className="px-3 py-2">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5 text-neutral-200">
                    {table.rows.slice(0, 10).map((row, rIdx) => (
                      <tr key={rIdx}>
                        {row.map((cell, cIdx) => (
                          <td key={cIdx} className="whitespace-nowrap px-3 py-1.5">{cell}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  )
}
