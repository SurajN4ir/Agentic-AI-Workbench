import { useEffect, useMemo, useState } from 'react'
import { Download, Eye, FileText, MessageSquare, RefreshCw, Trash2, X } from 'lucide-react'
import { api } from '../api/client'
import type { ArtifactInfo } from '../types/workbench'
import { MarkdownRenderer } from './MarkdownRenderer'

type PreviewState =
  | { title: string; kind: 'markdown'; text: string }
  | { title: string; kind: 'table'; headers: string[]; rows: string[][] }
  | { title: string; kind: 'code'; language: string; text: string }
  | { title: string; kind: 'image'; url: string }
  | { title: string; kind: 'text'; text: string }

type FormatFilter = 'all' | 'docx' | 'pdf' | 'xlsx' | 'pptx' | 'image' | 'text'

const PAGE_SIZE = 12

function parseDelimited(text: string, delimiter: string): { headers: string[]; rows: string[][] } {
  const lines = text.split(/\r?\n/).filter((l) => l.trim() !== '').slice(0, 101)
  const parsed = lines.map((line) => line.split(delimiter))
  return {
    headers: parsed[0] ?? [],
    rows: parsed.slice(1),
  }
}

export function Deliverables({ open }: { open: (id: string) => void }) {
  const [files, setFiles] = useState<ArtifactInfo[]>([])
  const [search, setSearch] = useState('')
  const [formatFilter, setFormatFilter] = useState<FormatFilter>('all')
  const [sortBy, setSortBy] = useState<'default' | 'name' | 'size_desc' | 'size_asc'>('default')
  const [page, setPage] = useState(1)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [preview, setPreview] = useState<PreviewState | null>(null)

  useEffect(() => {
    let active = true
    setBusy(true)
    setError('')
    api
      .myDeliverables()
      .then((rows) => {
        if (active) setFiles(rows)
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Failed to load files')
      })
      .finally(() => {
        if (active) setBusy(false)
      })
    return () => {
      active = false
    }
  }, [refresh])

  useEffect(() => {
    return () => {
      if (preview?.kind === 'image') {
        URL.revokeObjectURL(preview.url)
      }
    }
  }, [preview])

  const closePreview = () => {
    setPreview((prev) => {
      if (prev?.kind === 'image') URL.revokeObjectURL(prev.url)
      return null
    })
  }

  async function read(file: ArtifactInfo, inspect = false) {
    setError('')
    try {
      const blob = await api.downloadArtifact(file.session_id, file.filename)
      if (inspect) {
        const lower = file.filename.toLowerCase()
        if (/\.(svg|png|jpe?g|webp)$/i.test(lower)) {
          const url = URL.createObjectURL(blob)
          setPreview({ title: file.filename, kind: 'image', url })
          return
        }
        const text = await blob.slice(0, 64000).text()
        if (lower.endsWith('.md')) {
          setPreview({ title: file.filename, kind: 'markdown', text })
        } else if (lower.endsWith('.csv') || lower.endsWith('.tsv')) {
          const { headers, rows } = parseDelimited(text, lower.endsWith('.tsv') ? '\t' : ',')
          setPreview({ title: file.filename, kind: 'table', headers, rows })
        } else if (/\.(py|json|ya?ml|sql|ts|tsx|js|sh|mmd)$/i.test(lower)) {
          const ext = lower.split('.').pop() || 'text'
          setPreview({ title: file.filename, kind: 'code', language: ext, text })
        } else {
          setPreview({ title: file.filename, kind: 'text', text })
        }
        return
      }
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = file.filename.split('/').pop() || 'download'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000)
    } catch {
      setError('Could not read this file. Refresh the list to check availability.')
    }
  }

  async function removeFile(file: ArtifactInfo) {
    if (!window.confirm(`Delete '${file.filename}' permanently?`)) return
    setError('')
    try {
      await api.deleteArtifact(file.session_id, file.filename)
      if (preview?.title === file.filename) closePreview()
      setRefresh((r) => r + 1)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not delete file.')
    }
  }

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    const base = files.filter((f) => {
      if (q && !f.filename.toLowerCase().includes(q) && !f.session_id.toLowerCase().includes(q)) {
        return false
      }
      const lower = f.filename.toLowerCase()
      if (formatFilter === 'docx') return lower.endsWith('.docx')
      if (formatFilter === 'pdf') return lower.endsWith('.pdf')
      if (formatFilter === 'xlsx') return lower.endsWith('.xlsx')
      if (formatFilter === 'pptx') return lower.endsWith('.pptx')
      if (formatFilter === 'image') return /\.(svg|png|jpe?g|webp)$/i.test(lower)
      if (formatFilter === 'text') return /\.(txt|md|csv|tsv|json|py|mmd|sql|ya?ml)$/i.test(lower)
      return true
    })
    if (sortBy === 'name') return [...base].sort((a, b) => a.filename.localeCompare(b.filename))
    if (sortBy === 'size_desc') return [...base].sort((a, b) => b.size_bytes - a.size_bytes)
    if (sortBy === 'size_asc') return [...base].sort((a, b) => a.size_bytes - b.size_bytes)
    return base
  }, [files, search, formatFilter, sortBy])

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const shown = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  const canPreview = (name: string) => /\.(txt|md|csv|tsv|json|py|mmd|sql|ya?ml|svg|png|jpe?g|webp)$/i.test(name)

  return (
    <section className="overflow-auto p-5 md:p-8">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-2xl font-semibold text-white">Deliverables</h2>
            <p className="mt-1 text-xs text-neutral-400">
              Your session-isolated reports, spreadsheets, presentations, and diagrams ({files.length} total).
            </p>
          </div>
          <button
            type="button"
            onClick={() => setRefresh((r) => r + 1)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-xs text-neutral-200 hover:bg-white/10"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        <div className="flex flex-wrap gap-3">
          <input
            className="min-w-[220px] flex-1 rounded-lg border border-white/15 bg-white/5 px-3 py-2.5 text-sm text-white placeholder:text-neutral-500"
            aria-label="Filter files"
            placeholder="Search your generated files"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setPage(1)
            }}
          />
          <select
            aria-label="Sort deliverables"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
            className="rounded-lg border border-white/15 bg-[#171d25] px-3 py-2 text-xs text-neutral-200"
          >
            <option value="default">Most recent session</option>
            <option value="name">Filename A–Z</option>
            <option value="size_desc">Largest first</option>
            <option value="size_asc">Smallest first</option>
          </select>
        </div>

        <div className="flex flex-wrap gap-1.5 text-xs">
          {(
            [
              ['all', 'All'],
              ['docx', 'Word (.docx)'],
              ['pdf', 'PDF'],
              ['xlsx', 'Excel (.xlsx)'],
              ['pptx', 'Slides (.pptx)'],
              ['image', 'Images / SVG'],
              ['text', 'Text / Code'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setFormatFilter(key)
                setPage(1)
              }}
              className={`rounded-full border px-3 py-1 transition ${
                formatFilter === key
                  ? 'border-amber-300/60 bg-amber-300/15 text-amber-200'
                  : 'border-white/10 bg-white/[0.03] text-neutral-400 hover:text-white'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {error && (
          <p role="alert" className="rounded-lg border border-red-800/60 bg-red-950/30 px-3 py-2 text-xs text-red-300">
            {error}
          </p>
        )}

        {busy ? (
          <p className="text-sm text-neutral-400">Loading files…</p>
        ) : !shown.length && !error ? (
          <p className="text-sm text-neutral-400">
            {files.length ? 'No matching files.' : 'Use Export in Chat to create your first file.'}
          </p>
        ) : null}

        {preview && (
          <div className="rounded-xl border border-white/15 bg-[#12161c] p-4 space-y-3">
            <div className="flex items-center justify-between gap-2 border-b border-white/10 pb-2">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
                <FileText className="h-4 w-4 text-amber-300" />
                {preview.title}
                {preview.kind === 'text' || preview.kind === 'code' ? ' · first 64 KB' : ''}
              </h3>
              <button
                type="button"
                onClick={closePreview}
                className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1 text-xs text-neutral-300 hover:bg-white/10"
              >
                <X className="h-3.5 w-3.5" /> Close preview
              </button>
            </div>
            {preview.kind === 'markdown' && (
              <div className="max-h-96 overflow-y-auto pr-2">
                <MarkdownRenderer content={preview.text} />
              </div>
            )}
            {preview.kind === 'code' && (
              <div className="max-h-96 overflow-y-auto">
                <MarkdownRenderer content={`\`\`\`${preview.language}\n${preview.text}\n\`\`\``} />
              </div>
            )}
            {preview.kind === 'image' && (
              <div className="flex justify-center rounded-lg bg-white p-3">
                <img src={preview.url} alt={`Preview of ${preview.title}`} className="max-h-96 object-contain" />
              </div>
            )}
            {preview.kind === 'table' && (
              <div className="max-h-80 overflow-auto rounded-lg border border-white/10">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="sticky top-0 bg-neutral-900 text-neutral-200">
                    <tr>
                      {preview.headers.map((h, idx) => (
                        <th key={idx} className="border-b border-white/10 px-3 py-2 font-semibold">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/10">
                    {preview.rows.map((row, rIdx) => (
                      <tr key={rIdx} className="hover:bg-white/[0.03]">
                        {preview.headers.map((_, cIdx) => (
                          <td key={cIdx} className="px-3 py-1.5 font-mono text-neutral-300">
                            {row[cIdx] ?? ''}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {preview.kind === 'text' && (
              <pre className="max-h-80 overflow-auto whitespace-pre-wrap py-2 font-mono text-xs text-neutral-200">
                {preview.text}
              </pre>
            )}
          </div>
        )}

        <div className="space-y-2">
          {shown.map((file) => (
            <div
              key={file.session_id + '/' + file.filename}
              className="flex flex-wrap items-center gap-3 rounded-xl border border-white/10 bg-white/[0.02] px-4 py-3 text-sm"
            >
              <div className="min-w-0 flex-1 break-all">
                <strong className="text-white">{file.filename}</strong>
                <p className="mt-0.5 font-mono text-[11px] text-neutral-400">
                  {file.size_bytes.toLocaleString()} bytes · {file.mime_type} · {file.session_id}
                </p>
              </div>
              <button
                type="button"
                onClick={() => open(file.session_id)}
                className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1.5 text-xs text-neutral-200 hover:bg-white/10"
              >
                <MessageSquare className="h-3.5 w-3.5" /> Open chat
              </button>
              {canPreview(file.filename) && (
                <button
                  type="button"
                  onClick={() => void read(file, true)}
                  className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1.5 text-xs text-neutral-200 hover:bg-white/10"
                >
                  <Eye className="h-3.5 w-3.5" /> Preview
                </button>
              )}
              <button
                type="button"
                onClick={() => void read(file)}
                className="inline-flex items-center gap-1 rounded-lg border border-amber-300/30 bg-amber-300/10 px-2.5 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-300/20"
              >
                <Download className="h-3.5 w-3.5" /> Download
              </button>
              <button
                type="button"
                aria-label={`Delete ${file.filename}`}
                onClick={() => void removeFile(file)}
                className="inline-flex items-center gap-1 rounded-lg border border-red-800/40 px-2 py-1.5 text-xs text-red-300 hover:bg-red-950/50"
                title="Delete file"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between pt-2 text-xs text-neutral-400">
            <span>
              Page {safePage} of {totalPages} ({filtered.length} files)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-white/10 px-3 py-1.5 hover:bg-white/10 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded-lg border border-white/10 px-3 py-1.5 hover:bg-white/10 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
