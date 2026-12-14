import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { User } from '../types/auth'
import type { CitationDetail } from '../types/workbench'
import {
  ShieldCheck,
  Clock,
  CheckCircle2,
  XCircle,
  FileText,
  KeyRound,
  RefreshCw,
  AlertTriangle,
} from 'lucide-react'

type ApprovalItem = {
  id: string
  session_id: string | null
  requested_by_user_id: string
  requested_by_username: string
  action_type: string
  target_resource: string
  proposed_action: string
  evidence_summary: string
  citations: CitationDetail[] | null
  artifact_filename: string | null
  status: 'pending' | 'approved' | 'rejected'
  reviewer_username: string | null
  reviewer_comment: string | null
  authorization_digest: string | null
  created_at: string
  decided_at: string | null
}

interface ApprovalsConsoleProps {
  currentUser: User
}

export const ApprovalsConsole: React.FC<ApprovalsConsoleProps> = ({ currentUser }) => {
  const [items, setItems] = useState<ApprovalItem[]>([])
  const [filter, setFilter] = useState<'all' | 'pending' | 'approved' | 'rejected'>('all')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [comments, setComments] = useState<Record<string, string>>({})
  const [decidingId, setDecidingId] = useState<string | null>(null)

  const isSupervisor = currentUser.role === 'admin'

  const loadApprovals = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.listApprovals(filter === 'all' ? undefined : filter)
      setItems(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load approvals')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadApprovals()
  }, [filter])

  const handleDecision = async (approvalId: string, decision: 'approved' | 'rejected') => {
    setDecidingId(approvalId)
    setError(null)
    try {
      await api.decideApproval(approvalId, decision, comments[approvalId] || '')
      await loadApprovals()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Decision failed')
    } finally {
      setDecidingId(null)
    }
  }

  const pendingCount = items.filter((i) => i.status === 'pending').length

  return (
    <div className="h-full overflow-y-auto px-6 py-6 max-w-5xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="w-5 h-5 text-amber-400" />
            <h1 className="text-xl font-semibold text-white">Human Approvals Queue</h1>
            {pendingCount > 0 && (
              <span className="px-2 py-0.5 text-xs font-medium rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/30">
                {pendingCount} pending
              </span>
            )}
          </div>
          <p className="text-xs text-slate-400 mt-1">
            AI findings remain advisory until a supervisor authorizes operational actions or official report publication.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {(['all', 'pending', 'approved', 'rejected'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setFilter(tab)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition ${
                filter === tab
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                  : 'bg-white/5 text-slate-400 hover:text-white border border-white/10'
              }`}
            >
              {tab}
            </button>
          ))}
          <button
            onClick={() => void loadApprovals()}
            disabled={loading}
            className="p-2 rounded-lg bg-white/5 hover:bg-white/10 text-slate-300 border border-white/10 transition"
            title="Refresh approvals"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {!isSupervisor && (
        <div className="flex items-center gap-2.5 px-4 py-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-200 text-xs">
          <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400" />
          <span>
            Signed in as <strong>{currentUser.username}</strong> ({currentUser.role}). You can track your submitted approval requests here; only supervisors (admin) can approve or reject operational actions.
          </span>
        </div>
      )}

      {error && (
        <div className="px-4 py-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs">
          {error}
        </div>
      )}

      {items.length === 0 && !loading ? (
        <div className="rounded-2xl border border-white/10 bg-[#18181b] p-10 text-center">
          <ShieldCheck className="w-8 h-8 text-slate-500 mx-auto mb-3" />
          <p className="text-sm text-slate-300 font-medium">No approval requests in this view</p>
          <p className="text-xs text-slate-500 mt-1">
            Generate an engineering finding or deliverable in Chat and click &ldquo;Submit for Supervisor Approval&rdquo; to route an operational action here.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <div
              key={item.id}
              className="rounded-2xl border border-white/10 bg-[#18181b] p-5 space-y-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs uppercase tracking-wider px-2 py-0.5 rounded bg-white/5 text-slate-300 border border-white/10">
                      {item.action_type.replace(/_/g, ' ')}
                    </span>
                    <span className="text-xs text-slate-400">
                      Target: <strong className="text-slate-200">{item.target_resource}</strong>
                    </span>
                  </div>
                  <p className="text-sm font-medium text-white">{item.proposed_action}</p>
                </div>

                <div className="flex items-center gap-2">
                  {item.status === 'pending' && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-amber-500/15 text-amber-300 border border-amber-500/30">
                      <Clock className="w-3.5 h-3.5" />
                      Pending Review
                    </span>
                  )}
                  {item.status === 'approved' && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Approved
                    </span>
                  )}
                  {item.status === 'rejected' && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-red-500/15 text-red-300 border border-red-500/30">
                      <XCircle className="w-3.5 h-3.5" />
                      Rejected
                    </span>
                  )}
                </div>
              </div>

              <div className="rounded-xl bg-black/30 border border-white/5 p-3.5 text-xs text-slate-300 space-y-2">
                <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
                  Evidence &amp; Grounded Summary
                </div>
                <p className="whitespace-pre-wrap leading-relaxed">{item.evidence_summary}</p>
                <div className="flex flex-wrap items-center gap-3 pt-1 text-[11px] text-slate-400">
                  <span>Requested by: <strong className="text-slate-200">{item.requested_by_username}</strong></span>
                  {item.session_id && <span>Session: <code>{item.session_id}</code></span>}
                  {item.artifact_filename && (
                    <span className="inline-flex items-center gap-1 text-emerald-300">
                      <FileText className="w-3 h-3" />
                      {item.artifact_filename}
                    </span>
                  )}
                  {item.citations && item.citations.length > 0 && (
                    <span>{item.citations.length} verified citation(s)</span>
                  )}
                </div>
              </div>

              {item.status === 'pending' && isSupervisor && (
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <input
                    type="text"
                    value={comments[item.id] || ''}
                    onChange={(e) => setComments((prev) => ({ ...prev, [item.id]: e.target.value }))}
                    placeholder="Supervisor review note (optional)..."
                    className="flex-1 min-w-[220px] px-3 py-2 rounded-xl bg-black/40 border border-white/10 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500/50"
                  />
                  <button
                    onClick={() => void handleDecision(item.id, 'approved')}
                    disabled={decidingId === item.id}
                    className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-medium transition"
                  >
                    {decidingId === item.id ? 'Recording...' : 'Approve Action'}
                  </button>
                  <button
                    onClick={() => void handleDecision(item.id, 'rejected')}
                    disabled={decidingId === item.id}
                    className="px-4 py-2 rounded-xl bg-red-600/80 hover:bg-red-500 disabled:opacity-50 text-white text-xs font-medium transition"
                  >
                    Reject
                  </button>
                </div>
              )}

              {item.status !== 'pending' && (
                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/5 text-xs text-slate-400">
                  <div>
                    Reviewed by <strong className="text-slate-200">{item.reviewer_username}</strong>
                    {item.reviewer_comment && (
                      <span className="ml-2 text-slate-300">&mdash; &ldquo;{item.reviewer_comment}&rdquo;</span>
                    )}
                  </div>
                  {item.authorization_digest && (
                    <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 font-mono text-[11px]">
                      <KeyRound className="w-3 h-3" />
                      Auth Digest: {item.authorization_digest.slice(0, 16)}...
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
