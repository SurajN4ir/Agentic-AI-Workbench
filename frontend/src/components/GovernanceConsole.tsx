import React, { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { User } from '../types/auth'
import { Lock, ShieldCheck, UserPlus } from 'lucide-react'

export const GovernanceConsole: React.FC<{ currentUser: User }> = ({ currentUser }) => {
  const [summary, setSummary] = useState<any>(null)
  const [users, setUsers] = useState<User[]>([])
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [form, setForm] = useState({ username: '', name: '', password: '', role: 'analyst', email: '' })
  const [busy, setBusy] = useState(false)
  const [totpEnabled, setTotpEnabled] = useState(currentUser.totp_enabled)
  const [setupData, setSetupData] = useState<{ provisioning_uri: string; qr_code_base64: string } | null>(null)
  const [totpCode, setTotpCode] = useState('')
  const [workspaces, setWorkspaces] = useState<any[]>([])
  const [wsName, setWsName] = useState('')
  const [memberUserId, setMemberUserId] = useState('')
  const [memberWsId, setMemberWsId] = useState('')

  const loadWorkspaces = async () => { try { setWorkspaces(await api.listWorkspaces()) } catch { /* best effort */ } }
  useEffect(() => { void loadWorkspaces() }, [])

  const startTotpSetup = async () => {
    setError(null); setNotice(null)
    try { setSetupData(await api.totpSetup()) } catch (e) { setError(e instanceof Error ? e.message : '2FA setup failed') }
  }
  const enableTotp = async () => {
    setError(null); setNotice(null)
    try { await api.totpEnable(totpCode.trim()); setTotpEnabled(true); setSetupData(null); setTotpCode(''); setNotice('2FA enabled for your account. Next login will require a TOTP code.') }
    catch (e) { setError(e instanceof Error ? e.message : 'Enable failed') }
  }
  const disableTotp = async () => {
    setError(null); setNotice(null)
    try { await api.totpDisable(totpCode.trim()); setTotpEnabled(false); setTotpCode(''); setNotice('2FA disabled. Note: admin accounts cannot disable 2FA (server-enforced).') }
    catch (e) { setError(e instanceof Error ? e.message : 'Disable failed') }
  }
  const createWorkspace = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null)
    try { await api.createWorkspace(wsName); setWsName(''); await loadWorkspaces() }
    catch (err) { setError(err instanceof Error ? err.message : 'Create workspace failed') }
  }
  const addMember = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null)
    try { await api.addWorkspaceMember(memberWsId, memberUserId); setNotice('Member added to workspace.'); setMemberUserId('') }
    catch (err) { setError(err instanceof Error ? err.message : 'Add member failed') }
  }

  const load = async () => {
    setError(null)
    try { setSummary(await api.dashboardSummary()) } catch (e) { setError(e instanceof Error ? e.message : 'load failed') }
    if (currentUser.role === 'admin') {
      try { setUsers(await api.listUsers()) } catch { /* non-admin path message below */ }
    }
  }
  useEffect(() => { void load() }, [])

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError(null); setNotice(null)
    try {
      await api.createUser({ ...form, email: form.email || undefined })
      setNotice(`Created user '${form.username}'. Use Switch to sign in with this profile.`)
      setForm({ username: '', name: '', password: '', role: 'analyst', email: '' })
      setUsers(await api.listUsers())
    } catch (err) { setError(err instanceof Error ? err.message : 'Create failed') } finally { setBusy(false) }
  }

  const toggle = async (u: User) => {
    try { await api.setUserActive(u.id, !u.is_active); setUsers(await api.listUsers()) }
    catch (err) { setError(err instanceof Error ? err.message : 'Update failed') }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-[#181818] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold text-white flex items-center gap-2"><ShieldCheck className="h-5 w-5 text-emerald-400" /> AI Sovereignty, Governance &amp; Access</h2>
            <p className="mt-1 text-xs text-neutral-400">Live deployment configuration, RBAC user administration, and security posture. Nothing here claims air-gap certification — see the sovereignty note.</p>
          </div>
          <button onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#202020] px-3 py-2 text-xs text-neutral-200 hover:bg-white/5"><Lock className="h-3.5 w-3.5" /> Refresh posture</button>
        </div>
        {error && <div className="rounded-xl border border-red-800/70 bg-red-950/40 px-4 py-3 text-xs text-red-300">{error}</div>}
        {notice && <div className="rounded-xl border border-emerald-800/70 bg-emerald-950/40 px-4 py-3 text-xs text-emerald-300">{notice}</div>}

        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-2 text-xs">
          <h3 className="text-sm font-semibold text-white">Sovereignty &amp; network posture (live config)</h3>
          {summary ? <>
            <p className="text-neutral-300">Ollama endpoint: <span className="font-mono text-cyan-300">{summary.sovereignty?.ollama_base_url}</span> · Online: <strong>{String(summary.ollama?.online)}</strong> · Installed models: {summary.ollama?.installed_models?.length ?? 0}</p>
            <p className="text-neutral-300">STRICT_OFFLINE flag: {String(summary.sovereignty?.strict_offline_flag)} (informational only — does not enforce host isolation)</p>
            <p className="rounded-lg border border-amber-800/60 bg-amber-950/30 p-2.5 text-amber-200">{summary.sovereignty?.note}</p>
            <p className="text-neutral-400">Docker sandbox daemon: <span className="font-mono">{summary.docker_sandbox}</span> · GPU source: {summary.gpu?.source} · Pending approvals: {summary.pending_approvals}</p>
          </> : <p className="text-neutral-400">Loading posture…</p>}
        </section>

        {currentUser.role === 'admin' ? (
          <>
            <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2"><UserPlus className="h-4 w-4 text-cyan-400" /> Create user (admin)</h3>
              <p className="text-xs text-neutral-400">Choose analyst for file and chat practice. Admin also manages users and can inspect other users’ documents.</p>
              <form onSubmit={(e) => void createUser(e)} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {[['username', 'Username'], ['name', 'Full name'], ['email', 'Email (optional)'], ['password', 'Password (≥12 chars)']].map(([k, label]) => (
                  <label key={k} className="block text-[11px] text-neutral-400">{label}
                    <input type={k === 'password' ? 'password' : 'text'} required={k !== 'email'} minLength={k === 'password' ? 12 : k === 'username' ? 3 : 1} value={(form as any)[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} className="mt-1 w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
                  </label>
                ))}
                <label className="block text-[11px] text-neutral-400">Role
                  <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className="mt-1 w-full rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white">
                    {['engineer', 'analyst', 'operator', 'viewer', 'user', 'admin'].map((r) => <option key={r} value={r}>{r}</option>)}
                  </select>
                </label>
                <div className="flex items-end"><button disabled={busy} className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50">{busy ? 'Creating…' : 'Create user'}</button></div>
              </form>
            </section>
            <section className="rounded-2xl border border-white/10 bg-[#202020] p-4">
              <h3 className="mb-3 text-sm font-semibold text-white">Users ({users.length})</h3>
              <div className="space-y-2">
                {users.map((u) => (
                  <div key={u.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/5 bg-black/25 px-3 py-2 text-xs">
                    <span className="text-neutral-200"><strong>{u.username}</strong> · {u.name} · <span className="font-mono uppercase text-cyan-300">{u.role}</span> · 2FA {u.totp_enabled ? 'on' : 'off'} · {u.is_active ? 'active' : 'disabled'}</span>
                    <button disabled={u.id === currentUser.id} onClick={() => void toggle(u)} className="rounded-lg border border-white/10 px-2.5 py-1 text-neutral-200 hover:bg-white/5 disabled:opacity-40">{u.is_active ? 'Disable' : 'Enable'}</button>
                  </div>
                ))}
                {users.length === 0 && <p className="text-xs text-neutral-500">No users returned.</p>}
              </div>
            </section>
          </>
        ) : (
          <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 text-xs text-neutral-400">
            Signed in as {currentUser.username} ({currentUser.role}). User administration requires the admin role. Your workspace data (documents, assets, investigations, sessions) is scoped to your account; admins see all scopes for governance.
          </section>
        )}

        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2"><Lock className="h-4 w-4 text-amber-400" /> Two-factor authentication (TOTP) — {totpEnabled ? 'ENABLED' : 'not enabled'}</h3>
          <p className="text-[11px] text-neutral-400">Enroll: generate a setup QR, scan it with your authenticator app, then confirm with a 6-digit code. Disable requires a current TOTP code; admin accounts cannot disable 2FA (enforced server-side). Recovery: an admin can reset credentials via user administration; backup codes are generated at enrollment (see backend).</p>
          <div className="flex flex-wrap items-center gap-2">
            {!totpEnabled && <button onClick={() => void startTotpSetup()} className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-500">Start 2FA enrollment</button>}
            <input value={totpCode} onChange={(e) => setTotpCode(e.target.value)} placeholder="6-digit code" inputMode="numeric"
              className="w-36 rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 font-mono text-xs tracking-widest text-white" />
            {!totpEnabled
              ? <button disabled={totpCode.trim().length < 6} onClick={() => void enableTotp()} className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50">Confirm &amp; enable</button>
              : <button disabled={totpCode.trim().length < 6} onClick={() => void disableTotp()} className="rounded-lg border border-red-800/60 bg-red-950/40 px-3 py-1.5 text-xs font-medium text-red-300 hover:bg-red-900/50 disabled:opacity-50">Disable 2FA</button>}
          </div>
          {setupData && (
            <div className="flex flex-wrap items-start gap-4 rounded-xl border border-white/10 bg-black/25 p-3">
              <img src={setupData.qr_code_base64} alt="TOTP enrollment QR code" className="h-36 w-36 rounded-lg bg-white p-1" />
              <div className="min-w-0 flex-1 text-[11px] text-neutral-400">
                <p className="font-medium text-neutral-200">Scan this QR with your authenticator, then enter the 6-digit code above.</p>
                <p className="mt-2 break-all font-mono">{setupData.provisioning_uri}</p>
              </div>
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 space-y-3">
          <h3 className="text-sm font-semibold text-white">Workspaces (tenancy)</h3>
          <p className="text-[11px] text-neutral-400">Shared workspaces let team members see each other's assets/investigations created in that workspace. Private resources (no workspace) remain visible only to their owner (and admins). A default workspace is auto-created for every user.</p>
          <form onSubmit={(e) => void createWorkspace(e)} className="flex flex-wrap gap-2">
            <input required value={wsName} onChange={(e) => setWsName(e.target.value)} placeholder="New workspace name" className="rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 text-xs text-white" />
            <button className="rounded-lg bg-cyan-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500">Create workspace</button>
          </form>
          <div className="space-y-1.5">
            {workspaces.map((w) => (
              <div key={w.id} className="rounded-xl border border-white/5 bg-black/25 px-3 py-2 text-xs text-neutral-300">
                <span className="font-medium text-white">{w.name}</span> <span className="font-mono text-neutral-500">{w.slug}</span> · your role: <span className="text-cyan-300">{w.my_role}</span>
              </div>
            ))}
            {workspaces.length === 0 && <p className="text-xs text-neutral-500">No workspaces yet (a default one is created on first load).</p>}
          </div>
          <form onSubmit={(e) => void addMember(e)} className="flex flex-wrap items-end gap-2">
            <label className="block text-[11px] text-neutral-400">Workspace
              <select required value={memberWsId} onChange={(e) => setMemberWsId(e.target.value)} className="mt-1 block rounded-lg border border-white/10 bg-black/40 px-2 py-1.5 text-xs text-white">
                <option value="">Select…</option>
                {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
              </select>
            </label>
            <label className="block text-[11px] text-neutral-400">User ID to add (owner only)
              <input required value={memberUserId} onChange={(e) => setMemberUserId(e.target.value)} placeholder="user UUID" className="mt-1 block w-64 rounded-lg border border-white/10 bg-black/40 px-3 py-1.5 font-mono text-xs text-white" />
            </label>
            <button className="rounded-lg border border-white/15 bg-white/5 px-3 py-1.5 text-xs text-white hover:bg-white/10">Add member</button>
          </form>
        </section>

        <section className="rounded-2xl border border-white/10 bg-[#202020] p-4 text-xs text-neutral-400 space-y-1">
          <h3 className="text-sm font-semibold text-white">Workbench settings</h3>
          <p>Model role assignments are managed in <strong>Model Manager</strong> (admin). Security lab (garak) and integration health are in <strong>Security &amp; integrations</strong>. Every privileged action is written to the append-only audit trail (Observability &amp; Audit).</p>
        </section>
      </div>
    </div>
  )
}
