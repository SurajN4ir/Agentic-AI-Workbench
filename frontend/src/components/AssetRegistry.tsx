import React, { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { Activity, AlertTriangle, CheckCircle2, Plus, RefreshCw, ShieldAlert, Trash2, Wrench } from 'lucide-react'

export interface IndustrialAssetItem {
  id: string
  asset_code: string
  name: string
  asset_type: string
  location: string
  status: 'normal' | 'warning' | 'critical' | string
  health_score: number
  temperature_c: number | null
  vibration_mms: number | null
  pressure_psi: number | null
  linked_document: string | null
  notes: string | null
  updated_at: string
}

interface AssetRegistryProps {
  onInvestigateAsset: (asset: IndustrialAssetItem) => void
  onRequestApproval: (asset: IndustrialAssetItem) => void
}

export const AssetRegistry: React.FC<AssetRegistryProps> = ({
  onInvestigateAsset,
  onRequestApproval,
}) => {
  const [assets, setAssets] = useState<IndustrialAssetItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showCreate, setShowCreate] = useState(false)

  const [assetCode, setAssetCode] = useState('')
  const [name, setName] = useState('')
  const [assetType, setAssetType] = useState('Steam Turbine')
  const [location, setLocation] = useState('Plant Sector 1')
  const [tempC, setTempC] = useState('72.0')
  const [vibMms, setVibMms] = useState('2.4')
  const [pressurePsi, setPressurePsi] = useState('150.0')
  const [linkedDoc, setLinkedDoc] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [riskByAsset, setRiskByAsset] = useState<Record<string, any>>({})
  const [seeding, setSeeding] = useState(false)

  const handleSeed = async () => {
    setSeeding(true); setError(null)
    try {
      const r = await api.seedDemoAssets()
      await loadAssets()
      if (r.created?.length) setShowCreate(false)
    } catch (e) { setError(e instanceof Error ? e.message : 'Seed failed') } finally { setSeeding(false) }
  }

  const handleRisk = async (asset: IndustrialAssetItem) => {
    setError(null)
    try {
      const risk = await api.assetRisk(asset.id)
      setRiskByAsset((p) => ({ ...p, [asset.id]: risk }))
    } catch (e) { setError(e instanceof Error ? e.message : 'Risk failed') }
  }

  const loadAssets = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const token = api.getToken()
      const res = await fetch('/api/v1/assets', {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (!res.ok) throw new Error(`Failed loading assets (${res.status})`)
      setAssets(await res.json())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load assets')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadAssets()
  }, [loadAssets])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const token = api.getToken()
      const res = await fetch('/api/v1/assets', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          asset_code: assetCode,
          name,
          asset_type: assetType,
          location,
          temperature_c: tempC ? Number(tempC) : null,
          vibration_mms: vibMms ? Number(vibMms) : null,
          pressure_psi: pressurePsi ? Number(pressurePsi) : null,
          linked_document: linkedDoc.trim() || null,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || `Create failed (${res.status})`)
      setAssets((prev) => [data, ...prev])
      setShowCreate(false)
      setAssetCode('')
      setName('')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed registering asset')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      const token = api.getToken()
      const res = await fetch(`/api/v1/assets/${id}`, {
        method: 'DELETE',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (res.ok) {
        setAssets((prev) => prev.filter((a) => a.id !== id))
      }
    } catch {
      // ignore
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-white flex items-center gap-2">
              <Wrench className="h-5 w-5 text-amber-400" />
              Industrial Asset Registry &amp; Predictive Health
            </h2>
            <p className="mt-1 text-xs text-neutral-400">
              Register plant equipment, monitor threshold health scores, and dispatch AI incident investigations or HITL maintenance approvals.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => void handleSeed()} disabled={seeding} className="inline-flex items-center gap-1.5 rounded-lg border border-amber-800/60 bg-amber-950/40 px-3 py-2 text-xs font-medium text-amber-200 hover:bg-amber-900/50 disabled:opacity-50">
              {seeding ? 'Seeding…' : 'Seed Synthetic Demo Fleet'}
            </button>
            <button
              onClick={() => void loadAssets()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#202020] px-3 py-2 text-xs text-neutral-200 hover:bg-white/5"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
            <button
              onClick={() => setShowCreate(!showCreate)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              <Plus className="h-3.5 w-3.5" />
              Register Asset
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-red-800/70 bg-red-950/40 px-4 py-3 text-xs text-red-300">
            {error}
          </div>
        )}

        {showCreate && (
          <form onSubmit={(e) => void handleCreate(e)} className="rounded-2xl border border-white/15 bg-[#202020] p-4 space-y-4">
            <h3 className="text-sm font-semibold text-white">Register New Industrial Asset</h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Asset Code *</label>
                <input required value={assetCode} onChange={(e) => setAssetCode(e.target.value)} placeholder="TG-8500" className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Equipment Name *</label>
                <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Steam Turbine Generator" className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Asset Type</label>
                <input value={assetType} onChange={(e) => setAssetType(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Location</label>
                <input value={location} onChange={(e) => setLocation(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Temp (°C)</label>
                <input type="number" step="0.1" value={tempC} onChange={(e) => setTempC(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Vibration (mm/s)</label>
                <input type="number" step="0.1" value={vibMms} onChange={(e) => setVibMms(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Pressure (PSI)</label>
                <input type="number" step="0.1" value={pressurePsi} onChange={(e) => setPressurePsi(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
              <div>
                <label className="block text-[11px] text-neutral-400 mb-1">Linked Manual Filename</label>
                <input value={linkedDoc} onChange={(e) => setLinkedDoc(e.target.value)} placeholder="turbine_manual.pdf" className="w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="rounded-lg border border-white/10 px-3 py-1.5 text-xs text-neutral-300">Cancel</button>
              <button type="submit" disabled={submitting} className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500">
                {submitting ? 'Saving...' : 'Save Asset'}
              </button>
            </div>
          </form>
        )}

        {assets.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-white/15 bg-[#202020] p-8 text-center">
            <Activity className="mx-auto mb-2 h-6 w-6 text-neutral-500" />
            <p className="text-sm font-medium text-neutral-200">No industrial assets registered yet.</p>
            <p className="mt-1 text-xs text-neutral-400">
              Click Register Asset to add turbines, pumps, or compressors and track real threshold health scores.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {assets.map((asset) => {
              const isCritical = asset.status === 'critical'
              const isWarning = asset.status === 'warning'
              return (
                <div key={asset.id} className="rounded-2xl border border-white/10 bg-[#202020] p-4 flex flex-col justify-between space-y-4">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs font-bold text-cyan-300">{asset.asset_code}</span>
                        <h3 className="text-sm font-semibold text-white">{asset.name}</h3>
                        <p className="text-[11px] text-neutral-400">{asset.asset_type} · {asset.location}</p>
                      </div>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                          isCritical
                            ? 'bg-red-950/70 text-red-300 border border-red-700/60'
                            : isWarning
                            ? 'bg-amber-950/70 text-amber-300 border border-amber-700/60'
                            : 'bg-emerald-950/70 text-emerald-300 border border-emerald-700/60'
                        }`}
                      >
                        {isCritical ? <ShieldAlert className="h-3 w-3" /> : isWarning ? <AlertTriangle className="h-3 w-3" /> : <CheckCircle2 className="h-3 w-3" />}
                        {asset.status} ({asset.health_score}%)
                      </span>
                    </div>

                    <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl border border-white/5 bg-black/25 p-2.5 font-mono text-[11px]">
                      <div>
                        <div className="text-[9px] text-neutral-500">TEMP</div>
                        <div className="text-neutral-200">{asset.temperature_c ?? '—'} °C</div>
                      </div>
                      <div>
                        <div className="text-[9px] text-neutral-500">VIBRATION</div>
                        <div className="text-neutral-200">{asset.vibration_mms ?? '—'} mm/s</div>
                      </div>
                      <div>
                        <div className="text-[9px] text-neutral-500">PRESSURE</div>
                        <div className="text-neutral-200">{asset.pressure_psi ?? '—'} psi</div>
                      </div>
                    </div>

                    {asset.linked_document && (
                      <div className="mt-2 font-mono text-[10px] text-neutral-400 truncate">
                        Manual: <span className="text-cyan-300">{asset.linked_document}</span>
                      </div>
                    )}

                    {riskByAsset[asset.id] && (
                      <div className="mt-3 rounded-xl border border-purple-800/50 bg-purple-950/20 p-2.5 text-[11px] text-neutral-300 space-y-1">
                        <div className="font-semibold text-purple-200">Predictive risk — {riskByAsset[asset.id].readings_count} readings ({riskByAsset[asset.id].data_sources.join(', ')})</div>
                        <div className="font-mono text-[10px] text-neutral-400">
                          Temp trend {riskByAsset[asset.id].trends.temperature_c.slope_per_reading ?? '—'}/reading · Vib trend {riskByAsset[asset.id].trends.vibration_mms.slope_per_reading ?? '—'}/reading · Anomalies(z&gt;3): {riskByAsset[asset.id].trends.temperature_c.anomaly_count_z_gt_3 + riskByAsset[asset.id].trends.vibration_mms.anomaly_count_z_gt_3}
                        </div>
                        <ul className="list-disc pl-4">
                          {riskByAsset[asset.id].recommendations_for_human_review.map((r: string, i: number) => <li key={i}>{r}</li>)}
                        </ul>
                        <p className="text-[10px] text-neutral-500">{riskByAsset[asset.id].basis}</p>
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/10">
                    <div className="flex gap-1.5">
                      <button
                        onClick={() => onInvestigateAsset(asset)}
                        className="rounded-lg border border-cyan-800/60 bg-cyan-950/40 px-2.5 py-1 text-[11px] font-medium text-cyan-300 hover:bg-cyan-900/50"
                      >
                        Investigate
                      </button>
                      <button
                        onClick={() => onRequestApproval(asset)}
                        className="rounded-lg border border-amber-800/60 bg-amber-950/40 px-2.5 py-1 text-[11px] font-medium text-amber-300 hover:bg-amber-900/50"
                      >
                        Work Order
                      </button>
                      <button
                        onClick={() => void handleRisk(asset)}
                        className="rounded-lg border border-purple-800/60 bg-purple-950/40 px-2.5 py-1 text-[11px] font-medium text-purple-300 hover:bg-purple-900/50"
                      >
                        Predictive Risk
                      </button>
                    </div>
                    <button
                      onClick={() => void handleDelete(asset.id)}
                      className="p-1.5 rounded text-neutral-500 hover:text-red-400 hover:bg-white/5"
                      title="Delete asset"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
