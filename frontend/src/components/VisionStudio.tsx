import React, { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { AlertTriangle, CheckCircle2, Eye, FileText, Sparkles, Upload } from 'lucide-react'
import { MarkdownRenderer } from './MarkdownRenderer'

interface VisionInspectResult {
  filename: string
  width: number
  height: number
  ocr_text: string
  ocr_engine: string
  ocr_confidence: number
  vision_model: string
  vision_status: string
  vision_analysis: string
  latency_ms: number
}

interface VisionStudioProps {
  onSendToWorkbench: (prompt: string) => void
}

export const VisionStudio: React.FC<VisionStudioProps> = ({ onSendToWorkbench }) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [prompt, setPrompt] = useState(
    'Inspect this industrial equipment image for gauge readings, nameplate text, visible wear, or safety anomalies.'
  )
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<VisionInspectResult | null>(null)
  const [history, setHistory] = useState<any[]>([])

  const loadHistory = async () => { try { setHistory(await api.listVisionInspections()) } catch { /* best effort */ } }
  useEffect(() => { void loadHistory() }, [])
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl)
    }
  }, [previewUrl])

  const handleFileChange = (file: File | null) => {
    setSelectedFile(file)
    setResult(null)
    setError(null)
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    setPreviewUrl(file ? URL.createObjectURL(file) : null)
  }

  const handleInspect = async () => {
    if (!selectedFile) return
    setRunning(true)
    setError(null)
    try {
      const formData = new FormData()
      formData.append('file', selectedFile)
      formData.append('prompt', prompt)
      const token = api.getToken()
      const res = await fetch('/api/v1/knowledge/vision-inspect', {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: formData,
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || `Inspection failed (${res.status})`)
      setResult(data)
      void loadHistory()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Vision inspection failed')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-5 sm:p-8">
      <div className="mx-auto max-w-7xl space-y-7">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-white flex items-center gap-2">
              <Eye className="h-5 w-5 text-purple-400" />
              Vision Inspection &amp; OCR Studio
            </h2>
            <p className="mt-1 text-xs text-neutral-400">
              Upload an equipment photo, gauge, or nameplate to run local OCR + open-weight multimodal inspection.
            </p>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            accept=".png,.jpg,.jpeg,.webp,.bmp,.tiff"
            className="hidden"
            onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-2 rounded-lg bg-purple-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-purple-500"
          >
            <Upload className="h-3.5 w-3.5" />
            Select Equipment Image
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-red-800/70 bg-red-950/40 px-4 py-3 text-xs text-red-300">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Image Canvas + Prompt */}
          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Inspection Canvas</span>
              {selectedFile && <span className="font-mono text-neutral-300">{selectedFile.name}</span>}
            </div>
            <div className="flex min-h-[260px] items-center justify-center rounded-xl border border-dashed border-white/15 bg-black/30 p-3">
              {previewUrl ? (
                <img src={previewUrl} alt="Inspection preview" className="max-h-[320px] rounded-lg object-contain" />
              ) : (
                <button
                  onClick={() => fileInputRef.current?.click()}
                  className="text-center text-xs text-neutral-400 hover:text-white"
                >
                  <Upload className="mx-auto mb-2 h-6 w-6 text-neutral-500" />
                  Click to upload PNG, JPG, WEBP, or TIFF
                </button>
              )}
            </div>
            <div>
              <label className="block text-[11px] font-medium text-neutral-400 mb-1">Inspection Prompt</label>
              <textarea
                rows={2}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                className="w-full rounded-xl border border-white/10 bg-black/30 p-2.5 text-xs text-white focus:border-purple-500/60 focus:outline-none"
              />
            </div>
            <button
              onClick={() => void handleInspect()}
              disabled={!selectedFile || running}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-purple-600 to-cyan-600 px-4 py-2.5 text-xs font-semibold text-white hover:from-purple-500 hover:to-cyan-500 disabled:opacity-40"
            >
              <Sparkles className="h-4 w-4" />
              {running ? 'Running Local Vision & OCR...' : 'Run Multimodal Inspection'}
            </button>
          </div>

          {/* Results Panel */}
          <div className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-4">
            <div className="flex items-center justify-between text-xs text-neutral-400">
              <span>Multimodal Diagnostics</span>
              {result && <span className="font-mono text-emerald-400">{result.latency_ms} ms</span>}
            </div>

            {!result ? (
              <div className="flex min-h-[300px] items-center justify-center rounded-xl border border-white/5 bg-black/20 p-6 text-center text-xs text-neutral-500">
                Upload an image and click Run Multimodal Inspection to view OCR text and local VLM findings.
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-2 text-[11px] font-mono">
                  <span className="rounded bg-black/40 border border-white/10 px-2 py-0.5 text-neutral-300">
                    {result.width}x{result.height}px
                  </span>
                  <span className="rounded bg-cyan-950/60 border border-cyan-800/60 px-2 py-0.5 text-cyan-300">
                    VLM: {result.vision_model}
                  </span>
                  <span className="rounded bg-emerald-950/60 border border-emerald-800/60 px-2 py-0.5 text-emerald-300">
                    OCR: {result.ocr_engine}
                  </span>
                </div>

                <div className="rounded-xl border border-white/10 bg-black/25 p-3">
                  <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-neutral-200">
                    {result.vision_status === 'ok' ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                    )}
                    Vision Assessment
                  </div>
                  <div className="text-xs leading-relaxed text-neutral-300">
                    <MarkdownRenderer content={result.vision_analysis || `Vision model status: ${result.vision_status}`} />
                  </div>
                </div>

                <div className="rounded-xl border border-white/10 bg-black/25 p-3">
                  <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-neutral-200">
                    <FileText className="h-3.5 w-3.5 text-cyan-400" />
                    Extracted text
                  </div>
                  <p className="mb-2 text-xs leading-relaxed text-amber-200">
                    {result.ocr_engine === 'tesseract' && result.ocr_confidence > 0
                      ? `Average word confidence ${Math.round(result.ocr_confidence * 100)}%. `
                      : ''}
                    Check serial numbers, decimal points and units against the image before using these values.
                  </p>
                  <pre className="max-h-40 overflow-y-auto whitespace-pre-wrap font-mono text-[11px] text-neutral-300">
                    {result.ocr_text || '(No text extracted)'}
                  </pre>
                </div>

                <button
                  onClick={() =>
                    onSendToWorkbench(
                      `Analyze these inspection findings from '${result.filename}' against Knowledge Hub manuals:\n\nOCR:\n${result.ocr_text}\n\nVision:\n${result.vision_analysis}`
                    )
                  }
                  className="w-full rounded-xl border border-cyan-700/60 bg-cyan-950/40 px-3 py-2 text-xs font-medium text-cyan-300 hover:bg-cyan-900/50"
                >
                  Cross-Check Findings in AI Chat Workbench
                </button>
              </div>
            )}
          </div>
        </div>
        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-400">Inspection History ({history.length}) — persisted, owner-scoped</h3>
          {history.length === 0 ? <p className="text-xs text-neutral-500">No inspections recorded yet.</p> : history.slice(0, 8).map((h) => (
            <div key={h.inspection_id} className="rounded-xl border border-white/5 bg-black/25 px-3 py-2 text-[11px] text-neutral-300">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span><span className="font-mono text-purple-300">{h.filename}</span> · {h.vision_model} · {h.vision_status} · {new Date(h.created_at).toLocaleString()}</span>
                <button
                  onClick={() => void (async () => {
                    try { await api.verifyVisionInspection(h.inspection_id, !h.verified_by_human); await loadHistory() }
                    catch (e) { setError(e instanceof Error ? e.message : 'Verification update failed') }
                  })()}
                  className={`rounded-lg border px-2 py-1 ${h.verified_by_human ? 'border-emerald-700/60 bg-emerald-950/50 text-emerald-300' : 'border-white/10 text-neutral-300 hover:bg-white/5'}`}
                >
                  {h.verified_by_human ? '✓ Human verified' : 'Mark human-verified'}
                </button>
              </div>
              <p className="mt-1 line-clamp-2 text-neutral-400">{h.vision_analysis || '(no vision analysis)'}</p>
            </div>
          ))}
        </section>
      </div>
    </div>
  )
}
