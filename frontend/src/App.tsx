import React, { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { api } from './api/client'
import type { HealthStatus, User } from './types/auth'
import type { ArtifactInfo, CitationDetail, RouteDecision, ToolResultItem } from './types/workbench'
import {
  Shield,
  Server,
  User as UserIcon,
  LogOut,
  Cpu,
  Database,
  Terminal,
  FileText,
  Download,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Sparkles,
  Award,
  Plus,
  MessageSquare,
  BookOpen,
  ArrowUp,
  Paperclip,
  Eye,
  EyeOff,
  LayoutDashboard,
  ShieldCheck,
  Lock,
  BarChart3,
  Activity,
  FileSearch,
  GitBranch,
  Wrench,
} from 'lucide-react'
const BenchmarkDashboard = lazy(() => import('./components/BenchmarkDashboard').then((m) => ({ default: m.BenchmarkDashboard })))
const KnowledgeHub = lazy(() => import('./components/KnowledgeHub').then((m) => ({ default: m.KnowledgeHub })))
const IntegrationConsole = lazy(() => import('./components/IntegrationConsole').then((m) => ({ default: m.IntegrationConsole })))
const TelemetryAnalyzer = lazy(() => import('./components/TelemetryAnalyzer').then((m) => ({ default: m.TelemetryAnalyzer })))
const VisionStudio = lazy(() => import('./components/VisionStudio').then((m) => ({ default: m.VisionStudio })))
const ModelManager = lazy(() => import('./components/ModelManager').then((m) => ({ default: m.ModelManager })))
const ObservabilityConsole = lazy(() => import('./components/ObservabilityConsole').then((m) => ({ default: m.ObservabilityConsole })))
const ApprovalsConsole = lazy(() => import('./components/ApprovalsConsole').then((m) => ({ default: m.ApprovalsConsole })))
import { CitationInspectorDrawer } from './components/CitationInspectorDrawer'
import { OperationsOverview } from './components/OperationsOverview'
import { AssetRegistry, type IndustrialAssetItem } from './components/AssetRegistry'
import { IncidentInvestigation } from './components/IncidentInvestigation'
import { PipelineInspector } from './components/PipelineInspector'
import { GovernanceConsole } from './components/GovernanceConsole'

type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations?: CitationDetail[]
  citationsVerified?: boolean | null
  modelUsed?: string
  durationMs?: number
}

type ChatConversation = {
  id: string
  title: string
  messages: ChatMessage[]
}

const createSessionId = () => 'session_' + Math.random().toString(36).substring(2, 9)

export const App: React.FC = () => {
  // Auth & System Health
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [ready, setReady] = useState<HealthStatus | null>(null)
  const [currentUser, setCurrentUser] = useState<User | null>(null)
  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('')
  const [loginError, setLoginError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [tempToken, setTempToken] = useState<string | null>(null)
  const [totpCode, setTotpCode] = useState('')

  // Active application area.
  const [activeTab, setActiveTab] = useState<
    | 'overview'
    | 'workbench'
    | 'knowledge'
    | 'telemetry'
    | 'vision'
    | 'assets'
    | 'investigation'
    | 'pipeline'
    | 'sandbox'
    | 'models'
    | 'approvals'
    | 'benchmarks'
    | 'observability'
    | 'governance'
    | 'integrations'
  >('workbench')
  const [selectedAssetForInvestigation, setSelectedAssetForInvestigation] = useState<IndustrialAssetItem | null>(null)

  // Approval submission modal state
  const [showApprovalModal, setShowApprovalModal] = useState(false)
  const [approvalActionType, setApprovalActionType] = useState<'publish_engineering_assessment' | 'schedule_maintenance_inspection' | 'flag_equipment_review'>('publish_engineering_assessment')
  const [approvalTarget, setApprovalTarget] = useState('Turbine Unit')
  const [approvalAction, setApprovalAction] = useState('')
  const [approvalEvidence, setApprovalEvidence] = useState('')
  const [approvalArtifact, setApprovalArtifact] = useState<string>('')
  const [approvalBusy, setApprovalBusy] = useState(false)
  const [approvalNotice, setApprovalNotice] = useState<string | null>(null)

  // Workbench State
  const [prompt, setPrompt] = useState('')
  const [roleOverride, setRoleOverride] = useState<string>('auto')
  const [attachedFile, setAttachedFile] = useState<{ filename: string; chunks: number } | null>(null)
  const [uploadingAttachment, setUploadingAttachment] = useState(false)
  const chatFileInputRef = useRef<HTMLInputElement | null>(null)
  const [agentRunning, setAgentRunning] = useState(false)
  const [agentStatus, setAgentStatus] = useState<string | null>(null)
  const [routeDecision, setRouteDecision] = useState<RouteDecision | null>(null)
  const [liveTools, setLiveTools] = useState<ToolResultItem[]>([])
  const [citationDetails, setCitationDetails] = useState<CitationDetail[]>([])
  const [selectedCitation, setSelectedCitation] = useState<CitationDetail | null>(null)
  const [knowledgeTarget, setKnowledgeTarget] = useState<{
    documentId?: string | null
    filename?: string
    chunkId?: string | null
  } | null>(null)
  const [sessionArtifacts, setSessionArtifacts] = useState<ArtifactInfo[]>([])
  const [svgPreviewUrl, setSvgPreviewUrl] = useState<string | null>(null)
  const svgPreviewArtifact = sessionArtifacts.find((artifact) => artifact.filename.toLowerCase().endsWith('.svg'))
  const [currentSessionId, setCurrentSessionId] = useState<string>(createSessionId)
  const [conversations, setConversations] = useState<ChatConversation[]>([])
  const currentConversation = conversations.find((conversation) => conversation.id === currentSessionId) ?? {
    id: currentSessionId,
    title: 'New chat',
    messages: [],
  }

  useEffect(() => {
    let objectUrl: string | null = null
    let cancelled = false
    setSvgPreviewUrl(null)
    if (svgPreviewArtifact) {
      void api.downloadArtifact(svgPreviewArtifact.session_id, svgPreviewArtifact.filename)
        .then((blob) => {
          if (cancelled) return
          objectUrl = URL.createObjectURL(blob)
          setSvgPreviewUrl(objectUrl)
        })
        .catch(() => {
          if (!cancelled) setSvgPreviewUrl(null)
        })
    }
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [svgPreviewArtifact?.filename, svgPreviewArtifact?.session_id])

  // Docker Sandbox State
  const [sandboxCode, setSandboxCode] = useState([
    '# Industrial Telemetry & Tolerance Verification',
    'sensor_readings = [',
    '    {"asset": "P-101", "pressure_psi": 145.2, "temp_c": 68.4},',
    '    {"asset": "P-102", "pressure_psi": 142.8, "temp_c": 71.0},',
    '    {"asset": "T-900", "pressure_psi": 87.6,  "temp_c": 54.2},',
    ']',
    '',
    'avg_psi = sum(r["pressure_psi"] for r in sensor_readings) / len(sensor_readings)',
    'max_psi = max(r["pressure_psi"] for r in sensor_readings)',
    '',
    'print("=== SOVEREIGN WORKBENCH DOCKER AUDIT ===")',
    'for r in sensor_readings:',
    '    asset = r["asset"]',
    '    psi = r["pressure_psi"]',
    '    temp = r["temp_c"]',
    '    status = "ALERT" if psi > 140 else "NORMAL"',
    '    print(f"[{status}] Asset {asset}: {psi} PSI, {temp} C")',
    '',
    'print()',
    'print(f"Average System Pressure: {avg_psi:.2f} PSI")',
    'print(f"Peak Monitored Pressure: {max_psi:.2f} PSI")',
    'print("Docker container execution status: PASS (network=none, 512MB RAM)")',
  ].join('\n'))
  const [sandboxOutput, setSandboxOutput] = useState<string | null>(null)
  const [sandboxBusy, setSandboxBusy] = useState(false)
  // Math & Sandbox Quick Tester
  const [mathExpr, setMathExpr] = useState('integrate(x**2 * sin(x), x)')
  const [mathOperation, setMathOperation] = useState('integrate')
  const [mathOutput, setMathOutput] = useState<string | null>(null)
  const [showArtifactForm, setShowArtifactForm] = useState(false)
  const [artifactFormat, setArtifactFormat] = useState<'docx' | 'xlsx' | 'pptx' | 'pdf'>('docx')
  const [artifactTitle, setArtifactTitle] = useState('Engineering report')
  const [artifactContent, setArtifactContent] = useState('')
  const [artifactBusy, setArtifactBusy] = useState(false)
  const [artifactError, setArtifactError] = useState<string | null>(null)

  useEffect(() => {
    // Initial health checks & periodic auto-sync
    const poll = () => {
      api.checkHealth().then(setHealth).catch(() => setHealth({ status: 'unreachable' }))
      api.checkReady().then(setReady).catch(() => setReady({ status: 'not_ready', database: 'unreachable' }))
    }
    poll()
    const timer = setInterval(poll, 3000)

    if (api.getToken()) {
      api.getMe().then(setCurrentUser).catch(() => api.setToken(null))
    }
    return () => clearInterval(timer)
  }, [])

  // Hydrate persistent sessions from backend DB (fallback to localStorage cache)
  useEffect(() => {
    if (!currentUser) {
      setConversations([])
      return
    }
    let cancelled = false
    const hydrate = async () => {
      try {
        const remote = await api.listSessions(30)
        if (!cancelled && remote.length > 0) {
          const mapped: ChatConversation[] = remote.map((s) => ({
            id: s.id,
            title: s.title || 'Investigation',
            messages: [],
          }))
          setConversations(mapped)
          setCurrentSessionId(mapped[0].id)
          const detail = await api.getSessionDetail(mapped[0].id).catch(() => null)
          if (!cancelled && detail) {
            const loadedMsgs: ChatMessage[] = detail.messages.map((m) => ({
              id: m.id,
              role: m.role,
              content: m.content,
              citations: m.citations ?? undefined,
              citationsVerified: m.citations_verified ?? undefined,
              modelUsed: m.model_used ?? undefined,
              durationMs: m.duration_ms ?? undefined,
            }))
            setConversations((prev) =>
              prev.map((c) => (c.id === mapped[0].id ? { ...c, messages: loadedMsgs } : c))
            )
            const lastAns = [...loadedMsgs].reverse().find((m) => m.role === 'assistant')
            setCitationDetails(lastAns?.citations ?? [])
            void api.listArtifacts(mapped[0].id).then(setSessionArtifacts).catch(() => setSessionArtifacts([]))
          }
          return
        }
      } catch {
        // fallback to localStorage below
      }
      try {
        const saved = localStorage.getItem(`sovereign_chats_${currentUser.username}`)
        if (!cancelled && saved) {
          const parsed = JSON.parse(saved)
          if (Array.isArray(parsed) && parsed.length > 0) {
            setConversations(parsed)
            setCurrentSessionId(parsed[0].id)
          }
        }
      } catch {
        // ignore storage errors
      }
    }
    void hydrate()
    return () => {
      cancelled = true
    }
  }, [currentUser?.username])

  useEffect(() => {
    if (!currentUser) return
    try {
      localStorage.setItem(`sovereign_chats_${currentUser.username}`, JSON.stringify(conversations))
    } catch {
      // ignore storage errors
    }
  }, [conversations, currentUser?.username])

  const updateConversation = (sessionId: string, update: (conversation: ChatConversation) => ChatConversation) => {
    setConversations((previous) => previous.map((conversation) =>
      conversation.id === sessionId ? update(conversation) : conversation,
    ))
  }

  const handleNewChat = () => {
    const id = createSessionId()
    setConversations((previous) => [{ id, title: 'New chat', messages: [] }, ...previous].slice(0, 30))
    setCurrentSessionId(id)
    setPrompt('')
    setSessionArtifacts([])
    setAgentStatus(null)
    setRouteDecision(null)
    setLiveTools([])
    setCitationDetails([])
  }

  const handleSelectConversation = (conversation: ChatConversation) => {
    setCurrentSessionId(conversation.id)
    setPrompt('')
    setSessionArtifacts([])
    setAgentStatus(null)
    setRouteDecision(null)
    setLiveTools([])
    if (conversation.messages.length === 0) {
      void api.getSessionDetail(conversation.id).then((detail) => {
        const loadedMsgs: ChatMessage[] = detail.messages.map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          citations: m.citations ?? undefined,
          citationsVerified: m.citations_verified ?? undefined,
          modelUsed: m.model_used ?? undefined,
          durationMs: m.duration_ms ?? undefined,
        }))
        updateConversation(conversation.id, (prev) => ({ ...prev, messages: loadedMsgs }))
        const lastAns = [...loadedMsgs].reverse().find((m) => m.role === 'assistant')
        setCitationDetails(lastAns?.citations ?? [])
      }).catch(() => setCitationDetails([]))
    } else {
      const lastAnswer = [...conversation.messages].reverse().find((message) => message.role === 'assistant')
      setCitationDetails(lastAnswer?.citations ?? [])
    }
    void api.listArtifacts(conversation.id).then(setSessionArtifacts).catch(() => setSessionArtifacts([]))
  }


  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoginError(null)
    setLoading(true)
    try {
      const resp = await api.login(username, password)
      if (resp.requires_2fa && resp.temp_token) {
        setTempToken(resp.temp_token)
        setLoginError('Two-factor authentication enabled: enter the 6-digit TOTP code from your authenticator app.')
      } else {
        const user = await api.getMe()
        setCurrentUser(user)
        setPassword('')
      }
    } catch (err: unknown) {
      setLoginError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setLoading(false)
    }
  }

  const handleVerify2fa = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!tempToken) return
    setLoading(true); setLoginError(null)
    try {
      await api.verify2fa(tempToken, totpCode.trim())
      setTempToken(null); setTotpCode('')
      const user = await api.getMe()
      setCurrentUser(user)
      setPassword('')
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : '2FA verification failed')
    } finally { setLoading(false) }
  }

  const handleLogout = async () => {
    await api.logout()
    setCurrentUser(null)
  }

  // --- Attach & Index File Directly From Chat ---
  const handleChatFileAttach = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setUploadingAttachment(true)
    setAgentStatus(`Queueing multimodal ingestion for '${file.name}'...`)
    try {
      let job = await api.uploadDocumentAsync(file, 'default')
      setAgentStatus(`${job.stage} (${job.progress_pct}%)`)
      for (let attempt = 0; attempt < 120; attempt++) {
        if (job.status === 'completed' || job.status === 'failed') break
        await new Promise((resolve) => setTimeout(resolve, 600))
        job = await api.getIngestionJob(job.id)
        setAgentStatus(`${job.stage} (${job.progress_pct}%)`)
      }
      if (job.status === 'failed') {
        throw new Error(job.error_message || 'Background ingestion failed')
      }
      let chunkCount = 1
      if (job.document_id) {
        const docDetail = await api.getKnowledgeDocument(job.document_id).catch(() => null)
        if (docDetail) chunkCount = docDetail.total_chunks
      }
      setAttachedFile({ filename: job.filename || file.name, chunks: chunkCount })
      setAgentStatus(`Indexed '${job.filename || file.name}' (${chunkCount} chunks). Ask your question below.`)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Unknown error'
      setAgentStatus(`Upload failed: ${msg}`)
    } finally {
      setUploadingAttachment(false)
    }
  }

  // --- Run Agent with SSE Streaming ---
  const handleExecuteAgent = async () => {
    if (!prompt.trim() || agentRunning) return

    const rawPrompt = prompt.trim()
    const submittedPrompt =
      attachedFile && !rawPrompt.toLowerCase().includes(attachedFile.filename.toLowerCase())
        ? `${rawPrompt} (Refer to '${attachedFile.filename}')`
        : rawPrompt
    const assistantMessageId = `assistant_${Date.now()}`
    const userMessage: ChatMessage = { id: `user_${Date.now()}`, role: 'user', content: submittedPrompt }
    const assistantMessage: ChatMessage = { id: assistantMessageId, role: 'assistant', content: '' }
    setConversations((previous) => {
      const current = previous.find((conversation) => conversation.id === currentSessionId) ?? {
        id: currentSessionId,
        title: 'New chat',
        messages: [],
      }
      const updated: ChatConversation = {
        ...current,
        title: current.messages.length === 0 ? submittedPrompt.slice(0, 42) : current.title,
        messages: [...current.messages, userMessage, assistantMessage],
      }
      return [updated, ...previous.filter((conversation) => conversation.id !== currentSessionId)].slice(0, 30)
    })
    setPrompt('')
    setAgentRunning(true)
    setAgentStatus('Initiating Sovereign Agent loop...')
    setRouteDecision(null)
    setLiveTools([])
    setSessionArtifacts([])
    setCitationDetails([])
    setSelectedCitation(null)

    try {
      await api.streamAgentTask(
        submittedPrompt,
        (event, data) => {
          if (event === 'status') {
            setAgentStatus(data.status)
          } else if (event === 'route') {
            setRouteDecision(data)
            setAgentStatus(`Routed to ${data.role} via ${data.method} (${Math.round(data.confidence * 100)}%)`)
          } else if (event === 'tool_call') {
            setAgentStatus(`Executing tool: ${data.name}...`)
          } else if (event === 'tool_result') {
            setLiveTools((prev) => [...prev, data])
          } else if (event === 'done') {
            setAgentStatus(`Task finished (${data.status}) in ${data.duration_ms}ms`)
            if (data.citation_details) {
              const supportedCitations = data.citation_details.filter((citation: CitationDetail) => citation.status === 'SUPPORTED')
              setCitationDetails(supportedCitations)
              updateConversation(currentSessionId, (conversation) => ({
                ...conversation,
                messages: conversation.messages.map((message) => message.id === assistantMessageId
                  ? {
                      ...message,
                      content: data.response,
                      citations: supportedCitations,
                      citationsVerified: data.citations_verified ?? null,
                      modelUsed: data.model_used,
                      durationMs: data.duration_ms,
                    }
                  : message,
                ),
              }))
            } else {
              updateConversation(currentSessionId, (conversation) => ({
                ...conversation,
                messages: conversation.messages.map((message) => message.id === assistantMessageId
                  ? {
                      ...message,
                      content: data.response,
                      citationsVerified: data.citations_verified ?? null,
                      modelUsed: data.model_used,
                      durationMs: data.duration_ms,
                    }
                  : message,
                ),
              }))
            }
          }
        },
        roleOverride === 'auto' ? undefined : roleOverride,
        currentSessionId,
      )

      // Fetch artifacts generated during task
      const arts = await api.listArtifacts(currentSessionId)
      setSessionArtifacts(arts)
    } catch (err) {
      const errorMessage = `I couldn't complete that request: ${err instanceof Error ? err.message : String(err)}`
      setAgentStatus(errorMessage)
      updateConversation(currentSessionId, (conversation) => ({
        ...conversation,
        messages: conversation.messages.map((message) => message.id === assistantMessageId
          ? { ...message, content: errorMessage, citationsVerified: false }
          : message,
        ),
      }))
    } finally {
      setAgentRunning(false)
    }
  }

  const handleDownloadArtifact = async (filename: string) => {
    try {
      const blob = await api.downloadArtifact(currentSessionId, filename)
      const objectUrl = URL.createObjectURL(blob)
      const downloadLink = document.createElement('a')
      downloadLink.href = objectUrl
      downloadLink.download = filename.split('/').pop() || filename
      document.body.appendChild(downloadLink)
      downloadLink.click()
      downloadLink.remove()
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
    } catch (err) {
      setAgentStatus(`Download failed: ${err instanceof Error ? err.message : String(err)}`)
    }
  }

  const handleGenerateArtifact = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!artifactTitle.trim() || !artifactContent.trim() || artifactBusy) return
    setArtifactBusy(true)
    setArtifactError(null)
    try {
      const filename = artifactTitle.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '') || 'report'
      let payload: Parameters<typeof api.generateArtifact>[0]
      if (artifactFormat === 'xlsx') {
        const rows = artifactContent.split(/\r?\n/).filter((line) => line.trim()).map((line) => line.split('\t').map((cell) => cell.trim()))
        const headers = rows.shift() ?? []
        if (headers.length < 1 || rows.length < 1 || rows.some((row) => row.length !== headers.length)) {
          throw new Error('For XLSX, enter tab-separated rows: first line column headers, then one data row per line. Every row must have the same number of columns.')
        }
        payload = {
          format: 'xlsx', session_id: currentSessionId, filename: `${filename}.xlsx`,
          spreadsheet_spec: { filename: `${filename}.xlsx`, sheets: [{ name: artifactTitle.trim().slice(0, 31), headers, rows }] },
        }
      } else {
        const outputName = `${filename}.${artifactFormat}`
        const report = { title: artifactTitle.trim(), filename: outputName, sections: [{ heading: 'Report', body: artifactContent.trim() }] }
        payload = {
          format: artifactFormat, session_id: currentSessionId, filename: outputName,
          ...(artifactFormat === 'pptx' ? { presentation_spec: report } : { report_spec: report }),
        }
      }
      const created = await api.generateArtifact(payload)
      const artifacts = await api.listArtifacts(currentSessionId)
      setSessionArtifacts(artifacts.some((item) => item.filename === created.filename) ? artifacts : [created, ...artifacts])
      setAgentStatus(`Created ${created.filename} (${created.size_bytes.toLocaleString()} bytes). Use its download button to save it.`)
      setShowArtifactForm(false)
    } catch (err) {
      setArtifactError(err instanceof Error ? err.message : String(err))
    } finally {
      setArtifactBusy(false)
    }
  }



  // --- Quick Math Tester ---
  const handleRunSandboxCode = async () => {
    setSandboxBusy(true)
    setSandboxOutput(null)
    try {
      const res = await fetch('/api/v1/tools/sandbox', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${api.getToken()}`,
        },
        body: JSON.stringify({ code: sandboxCode, timeout_s: 15 }),
      })
      const resp = await res.json()
      if (!res.ok) {
        throw new Error(resp.detail || 'Sandbox execution failed')
      }
      const data = resp.data as { exit_code?: number; execution_time_ms?: number } | undefined
      const exitStatus = data?.exit_code !== undefined ? `Exit status: ${data.exit_code}` : resp.status
      const duration = data?.execution_time_ms ? ` (${data.execution_time_ms.toFixed(2)} ms)` : ''
      const isolation = resp.metadata?.isolated ? ' [Strict Isolation: network_mode=none]' : ''
      const outputText = resp.output || (resp.status === 'success' ? 'Execution succeeded with empty stdout' : resp.error || 'Execution failed')
      setSandboxOutput(`[Container ${exitStatus}]${duration}${isolation}\n\n${outputText}`)
    } catch (err) {
      setSandboxOutput(`Docker Execution Error: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setSandboxBusy(false)
    }
  }

  const handleRunMath = async () => {
    setMathOutput('Evaluating expression symbolically...')
    try {
      const res = await fetch('/api/v1/tools/math', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${api.getToken()}`,
        },
        body: JSON.stringify({
          expression: mathExpr,
          operation: mathOperation,
        }),
      })
      const data = await res.json()
      if (res.ok) {
        setMathOutput(data.output || data.result_text || JSON.stringify(data.data, null, 2))
      } else {
        setMathOutput(`Error: ${data.detail || 'Evaluation failed'}`)
      }
    } catch (err) {
      setMathOutput(`Error: ${err instanceof Error ? err.message : String(err)}`)
    }
  }

  // --- Render Synthesized Response with Interactive Clickable Citation Badges ---
  const renderResponseWithCitations = (text: string, citations: CitationDetail[] = citationDetails) => {
    const citationRegex = /(\[(?:Source(?:\s+\d+)?:?\s*)?[a-zA-Z0-9_\-.]+\.(?:pdf|docx|xlsx|csv|txt|png|jpg|jpeg|webp|tiff|bmp)(?:\s*[,|]\s*(?:Page|p\.?):?\s*\d+)?(?:[^\]]*)?\])/gi
    const parts = text.split(citationRegex)

    return parts.map((part, index) => {
      if (part.match(citationRegex)) {
        const matched = citations.find(
          (d) =>
            d.citation_text.toLowerCase() === part.toLowerCase() ||
            part.toLowerCase().includes(d.source_file.toLowerCase())
        )

        const isSupported = matched?.status === 'SUPPORTED'
        const isMismatch = matched?.status === 'UNSUPPORTED_NUMERIC'
        const isFabricated =
          matched?.status === 'FABRICATED_SOURCE' ||
          matched?.status === 'FABRICATED_PAGE' ||
          matched?.status === 'EMPTY_RETRIEVAL'

        return (
          <button
            key={index}
            type="button"
            onClick={() => {
              if (matched) {
                setSelectedCitation(matched)
              } else {
                setSelectedCitation({
                  citation_text: part,
                  source_file: part.replace(/[[\]]/g, ''),
                  associated_sentence: '',
                  status: 'UNVERIFIABLE_SEMANTIC',
                  reason: 'Citation inspected directly from synthesized response.',
                })
              }
            }}
            className={`inline-flex items-center gap-1 mx-1 px-2 py-0.5 rounded text-xs font-mono font-medium transition-all cursor-pointer border ${
              isSupported
                ? 'bg-emerald-950/80 text-emerald-300 border-emerald-700 hover:bg-emerald-900 shadow-sm'
                : isMismatch
                ? 'bg-amber-950/80 text-amber-300 border-amber-700 hover:bg-amber-900 shadow-sm'
                : isFabricated
                ? 'bg-red-950/80 text-red-300 border-red-700 hover:bg-red-900 shadow-sm'
                : 'bg-neutral-800 text-blue-300 border-neutral-700 hover:bg-neutral-700 shadow-sm'
            }`}
            title="Click to inspect source chunk, dense/sparse similarity, and grounding evidence"
          >
            {isSupported ? (
              <CheckCircle2 className="h-3 w-3 text-emerald-400" />
            ) : isMismatch ? (
              <AlertTriangle className="h-3 w-3 text-amber-400" />
            ) : isFabricated ? (
              <XCircle className="h-3 w-3 text-red-400" />
            ) : (
              <FileText className="h-3 w-3 text-blue-400" />
            )}
            <span>{part}</span>
          </button>
        )
      }
      return <span key={index}>{part}</span>
    })
  }

  return (
    <div className="min-h-screen w-full bg-black text-white flex flex-col font-sans selection:bg-neutral-800">
      {/* Top Sovereign Navigation Header */}
      <header className="border-b border-neutral-800 bg-neutral-950 px-6 py-3.5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-neutral-900 border border-neutral-700 flex items-center justify-center">
            <Shield className="h-5 w-5 text-white" />
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight text-white leading-tight flex items-center gap-2">
              ADAMN Workbench
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-400 border border-emerald-800 font-mono">
                LOCAL-FIRST
              </span>
            </h1>
            <p className="text-xs text-neutral-400">
              Sovereign Industrial Agentic AI Workbench &middot; Local-First Monolith
            </p>
          </div>
        </div>

        {/* Health Monitors & Status */}
        <div className="flex items-center gap-2.5 text-xs font-mono">
          <div className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded bg-cyan-950/50 border border-cyan-800/60 text-cyan-300">
            <Lock className="h-3 w-3" />
            <span>NO EXTERNAL API</span>
          </div>
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-neutral-900 border border-neutral-800">
            <Server className="h-3.5 w-3.5 text-neutral-400" />
            <span className="text-neutral-400">API:</span>
            <span className={health?.status === 'ok' ? 'text-emerald-400' : 'text-amber-400'}>
              {health?.status ?? '...'}
            </span>
          </div>

          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-neutral-900 border border-neutral-800">
            <Database className="h-3.5 w-3.5 text-neutral-400" />
            <span className="text-neutral-400">pgvector:</span>
            <span className={ready?.database === 'ok' ? 'text-emerald-400' : 'text-neutral-500'}>
              {ready?.database ?? 'standby'}
            </span>
          </div>

          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-neutral-900 border border-neutral-800">
            <Cpu className={`h-3.5 w-3.5 ${ready?.ollama === "ok" ? "text-emerald-400" : "text-amber-400"}`} />
            <span className="text-neutral-400">Ollama:</span>
            <span className={`font-semibold ${ready?.ollama === "ok" ? "text-emerald-400" : "text-amber-400"}`}>{ready?.ollama === "ok" ? "Online (GPU)" : (ready?.ollama ?? "standby")}</span>
          </div>

          {currentUser ? (
            <div className="flex items-center gap-3 pl-2 border-l border-neutral-800">
              <div className="flex items-center gap-2">
                <div className="h-6 w-6 rounded-full bg-slate-700 flex items-center justify-center text-xs font-bold text-white uppercase">
                  {currentUser.username[0]}
                </div>
                <div className="flex flex-col">
                  <span className="text-xs font-medium text-white">{currentUser.username}</span>
                  <span className="text-[10px] text-neutral-400 uppercase font-mono">{currentUser.role}</span>
                </div>
              </div>
              <button
                onClick={handleLogout}
                className="p-1.5 rounded hover:bg-neutral-800 text-neutral-400 hover:text-white transition-colors"
                title="Logout"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : null}
        </div>
      </header>

      {/* Main Workspace Body */}
      {!currentUser ? (
        /* Login Card */
        <div className="flex-1 flex items-center justify-center p-6">
          <div className="w-full max-w-sm rounded-xl border border-neutral-800 bg-neutral-950 p-6 shadow-2xl">
            <div className="flex items-center gap-2 mb-4">
              <UserIcon className="h-5 w-5 text-neutral-400" />
              <h2 className="text-lg font-semibold text-white">Sovereign Sign In</h2>
            </div>
            <p className="text-xs text-neutral-400 mb-6">
              Enter your local on-premise credentials to access the workbench.
            </p>

            {loginError && (
              <div className="mb-4 rounded-lg bg-red-950/60 border border-red-800/80 p-3 text-xs text-red-300">
                {loginError}
              </div>
            )}

            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label htmlFor="login-username" className="block text-xs font-medium text-neutral-400 mb-1">Username</label>
                <input
                  id="login-username"
                  autoComplete="username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-lg bg-neutral-900 border border-neutral-800 px-3 py-2 text-sm text-white focus:border-neutral-600 focus:outline-none"
                  required
                />
              </div>

              <div>
                <label htmlFor="login-password" className="block text-xs font-medium text-neutral-400 mb-1">Password</label>
                <div className="relative">
                  <input
                    id="login-password"
                    autoComplete="current-password"
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-lg bg-neutral-900 border border-neutral-800 px-3 py-2 pr-10 text-sm text-white focus:border-neutral-600 focus:outline-none"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-white p-1 rounded transition-colors"
                    title={showPassword ? 'Hide password' : 'Show password'}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full mt-2 rounded-lg bg-white text-black font-semibold py-2 px-4 text-sm hover:bg-neutral-200 transition-colors disabled:opacity-50"
              >
                {loading ? 'Authenticating...' : tempToken ? 'Use TOTP code below' : 'Sign In'}
              </button>
            </form>

            {tempToken && (
              <form onSubmit={handleVerify2fa} className="mt-4 space-y-3 rounded-lg border border-amber-800/60 bg-amber-950/30 p-3">
                <label className="block text-xs font-medium text-amber-200">Authenticator (TOTP) code</label>
                <div className="flex gap-2">
                  <input
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value)}
                    inputMode="numeric"
                    autoFocus
                    placeholder="123456"
                    className="w-full rounded-lg bg-neutral-900 border border-neutral-800 px-3 py-2 text-sm font-mono tracking-widest text-white focus:border-neutral-600 focus:outline-none"
                    required
                  />
                  <button type="submit" disabled={loading || totpCode.trim().length < 6} className="shrink-0 rounded-lg bg-amber-500 px-3 py-2 text-sm font-semibold text-black hover:bg-amber-400 disabled:opacity-50">
                    {loading ? '…' : 'Verify'}
                  </button>
                </div>
                <button type="button" onClick={() => { setTempToken(null); setLoginError(null) }} className="text-[11px] text-neutral-400 hover:text-white">Cancel 2FA step</button>
              </form>
            )}
          </div>
        </div>
      ) : (
        /* Authenticated conversational workspace */
        <div className="flex min-h-0 flex-1 overflow-hidden bg-[#212121]">
          <aside className="flex w-[60px] shrink-0 flex-col border-r border-white/10 bg-[#171717] p-2 md:w-[264px] md:p-3">
            <button
              onClick={handleNewChat}
              aria-label="New chat"
              title="New chat"
              className="mb-5 flex items-center justify-center gap-3 rounded-xl border border-white/10 px-2 py-3 text-sm text-white transition hover:bg-white/5 md:justify-start md:px-3"
            >
              <Plus className="h-4 w-4" />
              <span className="hidden md:inline">New chat</span>
            </button>

            <div className="space-y-1 overflow-y-auto pr-1">
              <button onClick={() => setActiveTab('overview')} aria-label="Operations Center" title="Operations Center" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'overview' ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30' : 'text-neutral-300 hover:bg-white/5'}`}>
                <LayoutDashboard className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Operations Center</span>
              </button>
              <button onClick={() => setActiveTab('workbench')} aria-label="Chat" title="Chat" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'workbench' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <MessageSquare className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Chat</span>
              </button>
              <button onClick={() => setActiveTab('knowledge')} aria-label="Knowledge Hub" title="Knowledge Hub" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'knowledge' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <BookOpen className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Knowledge Hub</span>
              </button>
              <button onClick={() => setActiveTab('telemetry')} aria-label="Data and Telemetry" title="Data & Telemetry" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'telemetry' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <BarChart3 className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Data & Telemetry</span>
              </button>
              <button onClick={() => setActiveTab('vision')} aria-label="Vision Inspection" title="Vision & OCR Studio" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'vision' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <Eye className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Vision & OCR</span>
              </button>
              <button onClick={() => setActiveTab('assets')} aria-label="Asset Registry" title="Asset Registry" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'assets' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <Wrench className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Asset Registry</span>
              </button>
              <button onClick={() => setActiveTab('investigation')} aria-label="Incident Investigation" title="AI Incident Investigation" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'investigation' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <FileSearch className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Incident Investigation</span>
              </button>
              <button onClick={() => setActiveTab('pipeline')} aria-label="Pipeline Inspector" title="Agent Pipeline Inspector" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'pipeline' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <GitBranch className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Pipeline Inspector</span>
              </button>
              <button onClick={() => setActiveTab('sandbox')} aria-label="Tools and Math" title="Tools & Math" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'sandbox' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <Terminal className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Code Sandbox</span>
              </button>
              <button onClick={() => setActiveTab('models')} aria-label="Model Manager" title="Local Model Manager" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'models' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <Cpu className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Model Manager</span>
              </button>
              <button onClick={() => setActiveTab('approvals')} aria-label="Approvals" title="Human Approvals" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'approvals' ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30' : 'text-neutral-300 hover:bg-white/5'}`}>
                <ShieldCheck className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Approvals</span>
              </button>
              <button onClick={() => setActiveTab('benchmarks')} aria-label="Evaluations" title="Evaluations" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'benchmarks' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <Award className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Evaluations</span>
              </button>
              <button onClick={() => setActiveTab('observability')} aria-label="Observability" title="System Observability & Audit" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'observability' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                <Activity className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Observability & Audit</span>
              </button>
              <button onClick={() => setActiveTab('governance')} aria-label="Governance" title="AI Sovereignty, Governance & Access" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'governance' ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30' : 'text-neutral-300 hover:bg-white/5'}`}>
                <ShieldCheck className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Governance & Access</span>
              </button>
              {currentUser.role === 'admin' && (
                <button onClick={() => setActiveTab('integrations')} aria-label="Security and integrations" title="Security & integrations" className={`flex w-full items-center justify-center gap-3 rounded-lg px-2 py-2 text-sm md:justify-start md:px-3 ${activeTab === 'integrations' ? 'bg-white/10 text-white' : 'text-neutral-300 hover:bg-white/5'}`}>
                  <Shield className="h-4 w-4 shrink-0" /><span className="hidden md:inline">Security & integrations</span>
                </button>
              )}
            </div>

            <div className="mb-2 mt-8 hidden px-3 text-[11px] font-semibold uppercase tracking-wide text-neutral-500 md:block">Recent chats</div>
            <div className="hidden min-h-0 flex-1 space-y-1 overflow-y-auto md:block">
              {conversations.length === 0 && <p className="px-3 py-2 text-xs text-neutral-500">Your chats appear here during this session.</p>}
              {conversations.map((conversation) => (
                <button
                  key={conversation.id}
                  onClick={() => handleSelectConversation(conversation)}
                  title={conversation.title}
                  className={`flex w-full items-center gap-3 truncate rounded-lg px-3 py-2.5 text-left text-xs transition ${currentSessionId === conversation.id ? 'bg-white/10 text-white' : 'text-neutral-400 hover:bg-white/5 hover:text-neutral-200'}`}
                >
                  <MessageSquare className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">{conversation.title}</span>
                </button>
              ))}
            </div>

            <div className="mt-3 border-t border-white/10 pt-3">
              <div className="flex items-center gap-3 rounded-lg px-2 py-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-700 text-xs font-semibold text-white">{currentUser.username[0].toUpperCase()}</div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-xs font-medium text-white">{currentUser.username}</div>
                  <div className="text-[10px] uppercase text-neutral-500">{currentUser.role}</div>
                </div>
                <span className="h-2 w-2 rounded-full bg-emerald-500" title="Authenticated" />
              </div>
            </div>
          </aside>

          <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
            <div className="flex h-12 shrink-0 items-center justify-between border-b border-white/10 px-4 md:px-6">
              <div className="flex items-center gap-2 text-sm font-medium text-neutral-100">
                {activeTab === 'overview'
                  ? 'Operations Center'
                  : activeTab === 'workbench'
                  ? 'Workbench'
                  : activeTab === 'knowledge'
                  ? 'Knowledge Hub'
                  : activeTab === 'telemetry'
                  ? 'Data & Telemetry'
                  : activeTab === 'vision'
                  ? 'Vision & OCR Studio'
                  : activeTab === 'assets'
                  ? 'Asset Registry'
                  : activeTab === 'investigation'
                  ? 'AI Incident Investigation'
                  : activeTab === 'pipeline'
                  ? 'Pipeline Inspector'
                  : activeTab === 'sandbox'
                  ? 'Tools & Math'
                  : activeTab === 'models'
                  ? 'Model Manager'
                  : activeTab === 'approvals'
                  ? 'Human Approvals'
                  : activeTab === 'benchmarks'
                  ? 'Evaluations'
                  : activeTab === 'observability'
                  ? 'Observability & Audit'
                  : activeTab === 'governance'
                  ? 'Governance & Access'
                  : 'Security & integrations'}
                <span className="rounded-full border border-white/10 px-2 py-0.5 text-[10px] font-normal text-neutral-400">LOCAL-FIRST</span>
              </div>
              <div className="flex items-center gap-3 text-[10px] text-neutral-500">
                {activeTab === 'workbench' && (
                  <span className="hidden rounded-full border border-emerald-800/70 bg-emerald-950/50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300 md:inline-flex items-center gap-1">
                    <ShieldCheck className="h-3 w-3" /> RETRIEVAL GUARD: ACTIVE
                  </span>
                )}
                <span className={health?.status === 'ok' ? 'text-emerald-400' : 'text-amber-400'}>API {health?.status ?? '...'}</span>
                <span className="hidden sm:inline">{currentSessionId}</span>
              </div>
            </div>

            <Suspense fallback={<div className="flex flex-1 items-center justify-center p-8 text-sm text-neutral-400" role="status">Loading module…</div>}>
            {activeTab === 'overview' && (
              <OperationsOverview
                health={health}
                ready={ready}
                currentUser={currentUser}
                onNavigate={(tab) => setActiveTab(tab)}
                onLaunchPrompt={(workflowPrompt) => {
                  setPrompt(workflowPrompt)
                  setActiveTab('workbench')
                }}
                onOpenDeliverableModal={() => {
                  setArtifactError(null)
                  setShowArtifactForm(true)
                }}
              />
            )}

            {activeTab === 'workbench' && (
              <div className="flex min-h-0 flex-1 flex-col">
                <div className="min-h-0 flex-1 overflow-y-auto">
                  {currentConversation.messages.length === 0 ? (
                    <div className="mx-auto flex min-h-full max-w-3xl flex-col justify-center px-5 pb-10 pt-12">
                      <div className="mb-8 text-center">
                        <div className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-white/10 bg-white/5">
                          <Sparkles className="h-6 w-6 text-emerald-300" />
                        </div>
                        <h2 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">What can I help you work on?</h2>
                        <p className="mt-3 text-sm text-neutral-400">Ask about your local documents, analyze engineering data, or create a deliverable.</p>
                      </div>
                      <div className="grid gap-3 sm:grid-cols-2">
                        {[
                          ['Query your documents', 'Find a value or threshold in your uploaded files and cite its source.'],
                          ['Attach & analyze a file', 'Upload a PDF, DOCX, CSV, XLSX, or TXT file directly with the paperclip button.'],
                          ['Check a calculation', 'Work through an engineering equation with deterministic SymPy tools.'],
                          ['Create a report', 'Generate a DOCX, XLSX, PPTX, or PDF deliverable.'],
                        ].map(([title, hint]) => (
                          <button
                            key={title}
                            onClick={() => {
                              if (title === 'Create a report') setShowArtifactForm(true)
                              else if (title === 'Attach & analyze a file') chatFileInputRef.current?.click()
                              else setPrompt(`${title}: ${hint}`)
                            }}
                            className="rounded-2xl border border-white/10 bg-[#252525] p-4 text-left transition hover:border-white/20 hover:bg-[#2c2c2c]"
                          >
                            <span className="block text-sm font-medium text-neutral-100">{title}</span>
                            <span className="mt-1 block text-xs leading-relaxed text-neutral-400">{hint}</span>
                          </button>
                        ))}
                      </div>
                      {sessionArtifacts.length > 0 && (
                        <div className="mt-6 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                          <div className="mb-3 flex items-center gap-2 text-sm font-medium text-neutral-200"><Download className="h-4 w-4 text-emerald-300" /> Generated files</div>
                          <div className="space-y-2">
                            {svgPreviewArtifact && svgPreviewUrl && (
                              <figure className="mb-3 overflow-hidden rounded-xl border border-white/10 bg-white p-2">
                                <img src={svgPreviewUrl} alt={`Preview of ${svgPreviewArtifact.filename}`} className="max-h-[420px] w-full object-contain" />
                                <figcaption className="px-2 pt-2 text-xs text-neutral-500">Conceptual diagram preview · open or download the SVG source for full size.</figcaption>
                              </figure>
                            )}
                            {sessionArtifacts.map((artifact) => (
                              <div key={artifact.filename} className="flex items-center justify-between gap-3 rounded-xl bg-black/20 px-3 py-2 text-xs">
                                <span className="min-w-0 truncate text-neutral-300">{artifact.filename} · {artifact.size_bytes.toLocaleString()} bytes</span>
                                <button onClick={() => void handleDownloadArtifact(artifact.filename)} className="shrink-0 rounded-lg border border-white/10 px-3 py-1.5 text-neutral-200 hover:bg-white/10">Download</button>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="mx-auto max-w-3xl space-y-8 px-4 py-8 sm:px-6">
                      {currentConversation.messages.map((message, index) => (
                        <div key={message.id} className={`flex gap-4 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                          {message.role === 'assistant' && <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-700/80"><Sparkles className="h-4 w-4 text-white" /></div>}
                          <div className={`min-w-0 ${message.role === 'user' ? 'max-w-[88%] rounded-3xl bg-[#303030] px-5 py-3.5 text-neutral-100' : 'max-w-full flex-1 pt-1 text-neutral-100'}`}>
                            {message.role === 'assistant' && message.content && (
                              <div className="mb-2.5 flex flex-wrap items-center gap-2 text-[11px]">
                                {message.modelUsed && (
                                  <span className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/5 px-2.5 py-0.5 font-mono text-[10px] text-neutral-300">
                                    {message.modelUsed}{typeof message.durationMs === 'number' ? ` · ${Math.round(message.durationMs)} ms` : ''}
                                  </span>
                                )}
                                {message.citationsVerified === true && (message.citations?.length ?? 0) > 0 && (
                                  <span className="inline-flex items-center gap-1 rounded-full border border-emerald-700/70 bg-emerald-950/60 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                                    <ShieldCheck className="h-3 w-3" />
                                    RETRIEVAL GUARD: CITATIONS VERIFIED ({message.citations?.length ?? 0})
                                  </span>
                                )}
                                {message.citationsVerified === false && (
                                  <span className="inline-flex items-center gap-1 rounded-full border border-amber-700/70 bg-amber-950/60 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
                                    <AlertTriangle className="h-3 w-3" />
                                    RETRIEVAL GUARD: REVIEW SOURCES
                                  </span>
                                )}
                                {message.citations?.map((citation, citationIndex) => (
                                  <button key={`${citation.source_file}-${citationIndex}`} onClick={() => setSelectedCitation(citation)} className="inline-flex items-center gap-1.5 rounded-full border border-cyan-800/70 bg-cyan-950/40 px-2.5 py-0.5 text-cyan-200 hover:bg-cyan-900/50">
                                    <FileText className="h-3 w-3" /> {citation.source_file}{citation.page_number ? ` · p.${citation.page_number}` : ''}
                                  </button>
                                ))}
                              </div>
                            )}
                            {message.content ? (
                              <div className="whitespace-pre-wrap text-[15px] leading-7">{message.role === 'assistant' ? renderResponseWithCitations(message.content, message.citations ?? []) : message.content}</div>
                            ) : agentRunning && index === currentConversation.messages.length - 1 ? (
                              <div className="flex items-center gap-2 py-2 text-sm text-neutral-400"><span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" /> Thinking through the request...</div>
                            ) : null}
                            {message.role === 'assistant' && index === currentConversation.messages.length - 1 && liveTools.length > 0 && (
                              <details className="mt-4 rounded-xl border border-white/10 bg-white/[0.03] p-3">
                                <summary className="cursor-pointer text-xs font-medium text-neutral-300">Why this answer / Evidence · {liveTools.length} tool call{liveTools.length === 1 ? '' : 's'}</summary>
                                <div className="mt-3 space-y-2">
                                  {liveTools.map((tool, toolIndex) => (
                                    <div key={`${tool.tool_name}-${toolIndex}`} className="rounded-lg bg-black/20 p-3 text-xs">
                                      <div className="mb-1 flex items-center gap-2"><span className={tool.status === 'success' ? 'text-emerald-300' : 'text-red-300'}>{tool.tool_name} · {tool.status}</span></div>
                                      <div className="whitespace-pre-wrap text-neutral-400">{tool.output || tool.error || JSON.stringify(tool.data, null, 2)}</div>
                                    </div>
                                  ))}
                                </div>
                              </details>
                            )}
                          </div>
                          {message.role === 'user' && <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neutral-600 text-xs font-semibold text-white">{currentUser.username[0].toUpperCase()}</div>}
                        </div>
                      ))}
                      {agentStatus && agentRunning && <div className="pl-12 text-xs text-neutral-500">{agentStatus}{routeDecision ? ` · ${routeDecision.role}` : ''}</div>}
                      {sessionArtifacts.length > 0 && (
                        <div className="ml-12 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                          <div className="mb-3 flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2 text-sm font-medium text-neutral-200"><Download className="h-4 w-4 text-emerald-300" /> Generated files</div>
                            <button
                              type="button"
                              onClick={() => {
                                const lastAssistant = [...currentConversation.messages].reverse().find((m) => m.role === 'assistant')
                                setApprovalTarget('Turbine Investigation Deliverable')
                                setApprovalAction(`Publish official engineering assessment (${sessionArtifacts[0]?.filename})`)
                                setApprovalEvidence(lastAssistant?.content?.slice(0, 1200) || 'Grounded findings verified against Knowledge Hub documents.')
                                setApprovalArtifact(sessionArtifacts[0]?.filename || '')
                                setApprovalNotice(null)
                                setShowApprovalModal(true)
                              }}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-500/25 transition"
                            >
                              <ShieldCheck className="h-3.5 w-3.5" /> Submit for Supervisor Approval
                            </button>
                          </div>
                          {approvalNotice && (
                            <div className="mb-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
                              {approvalNotice}
                            </div>
                          )}
                          <div className="space-y-2">
                            {sessionArtifacts.map((artifact) => (
                              <div key={artifact.filename} className="flex items-center justify-between gap-4 rounded-xl bg-black/20 px-3 py-2.5 text-xs">
                                <div className="min-w-0"><div className="truncate text-neutral-100">{artifact.filename}</div><div className="mt-0.5 text-neutral-500">{Math.round(artifact.size_bytes / 1024)} KB</div></div>
                                <button onClick={() => void handleDownloadArtifact(artifact.filename)} className="shrink-0 rounded-lg border border-white/10 px-3 py-1.5 text-neutral-200 hover:bg-white/10">Download</button>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                <div className="shrink-0 bg-gradient-to-t from-[#212121] via-[#212121] to-transparent px-3 pb-3 pt-5 sm:px-6 sm:pb-5">
                  <div className="mx-auto max-w-3xl">
                    <div className="rounded-[28px] border border-white/15 bg-[#303030] shadow-xl shadow-black/20 focus-within:border-white/25">
                      {attachedFile && (() => {
                        const lower = attachedFile.filename.toLowerCase()
                        const chipStyle = lower.endsWith('.csv') || lower.endsWith('.xlsx')
                          ? 'text-emerald-300'
                          : /\.(png|jpg|jpeg|webp|bmp|tiff)$/.test(lower)
                            ? 'text-purple-300'
                            : 'text-cyan-300'
                        return (
                          <div className="flex items-center justify-between border-b border-white/10 px-5 py-2 text-xs">
                            <span className={`inline-flex items-center gap-2 ${chipStyle}`}>
                              <Paperclip className="h-3.5 w-3.5" />
                              <span>Attached & indexed: <strong>{attachedFile.filename}</strong> ({attachedFile.chunks} chunks)</span>
                            </span>
                            <button type="button" onClick={() => setAttachedFile(null)} className="text-neutral-400 hover:text-white">×</button>
                          </div>
                        )
                      })()}
                      <input
                        ref={chatFileInputRef}
                        type="file"
                        onChange={(e) => void handleChatFileAttach(e)}
                        className="hidden"
                      />
                      <textarea
                        rows={2}
                        value={prompt}
                        onChange={(event) => setPrompt(event.target.value)}
                        onKeyDown={(event) => {
                          if (event.key === 'Enter' && !event.shiftKey) {
                            event.preventDefault()
                            void handleExecuteAgent()
                          }
                        }}
                        placeholder="Message your local workbench..."
                        aria-label="Message your local workbench"
                        className="max-h-48 min-h-[54px] w-full resize-y bg-transparent px-5 pb-2 pt-4 text-sm leading-6 text-white outline-none placeholder:text-neutral-400"
                      />
                      <div className="flex items-center justify-between gap-3 px-3 pb-3">
                        <div className="flex min-w-0 items-center gap-2">
                          <button type="button" disabled={uploadingAttachment} onClick={() => chatFileInputRef.current?.click()} title="Attach and index a document into Knowledge Hub" aria-label="Attach file" className="flex h-9 w-9 items-center justify-center rounded-full text-neutral-300 transition hover:bg-white/10 disabled:opacity-50"><Paperclip className="h-4 w-4" /></button>
                          <button type="button" onClick={() => {
                            setArtifactError(null)
                            const lastMsg = [...currentConversation.messages].reverse().find((m) => m.role === 'assistant' && m.content.trim())
                            if (lastMsg && !artifactContent.trim()) setArtifactContent(lastMsg.content)
                            setShowArtifactForm(true)
                          }} title="Create a downloadable report or spreadsheet" aria-label="Create a file" className="flex h-9 w-9 items-center justify-center rounded-full text-neutral-300 transition hover:bg-white/10"><FileText className="h-4 w-4" /></button>
                          <select value={roleOverride} onChange={(event) => setRoleOverride(event.target.value)} aria-label="Routing mode" className="max-w-[190px] rounded-full border border-white/10 bg-transparent px-3 py-2 text-[11px] text-neutral-300 outline-none hover:bg-white/5">
                            <option value="auto">Auto routing</option>
                            <option value="reasoning">Reasoning model</option>
                            <option value="coding">Coding model</option>
                            <option value="vision">Vision / OCR model</option>
                          </select>
                          <span className="hidden text-[10px] text-neutral-500 lg:inline">Local model · verify important answers</span>
                        </div>
                        <button onClick={() => void handleExecuteAgent()} disabled={agentRunning || !prompt.trim()} aria-label={agentRunning ? 'Generating response' : 'Send message'} className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white text-black transition hover:bg-neutral-200 disabled:cursor-not-allowed disabled:bg-neutral-600 disabled:text-neutral-400">
                          {agentRunning ? <span className="h-3 w-3 animate-pulse rounded-full bg-current" /> : <ArrowUp className="h-5 w-5" />}
                        </button>
                      </div>
                    </div>
                    <p className="mt-2 text-center text-[10px] text-neutral-500">Responses can be wrong. Check source citations before relying on them.</p>
                  </div>
                </div>
              </div>
            )}

            {/* Other existing workbench areas remain available from the sidebar. */}
            {activeTab === 'knowledge' && <KnowledgeHub currentUser={currentUser} initialTarget={knowledgeTarget} onClearTarget={() => setKnowledgeTarget(null)} />}
            {activeTab === 'telemetry' && (
              <TelemetryAnalyzer
                onSendToAI={(analysisPrompt) => {
                  setPrompt(analysisPrompt)
                  setActiveTab('workbench')
                }}
              />
            )}

            {activeTab === 'sandbox' && (
              <div className="flex-1 overflow-y-auto p-6">
                <div className="mx-auto flex max-w-6xl flex-col gap-6 lg:flex-row">
                  {/* Docker Container Sandbox */}
                  <div className="w-full rounded-2xl border border-white/10 bg-[#202020] p-5 lg:w-3/5">
                    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-4">
                      <div>
                        <h2 className="text-base font-semibold text-white">Isolated Docker Execution Sandbox</h2>
                        <p className="mt-0.5 text-xs text-neutral-400">Untrusted Python code executes strictly inside an isolated container with zero host egress.</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <span className="rounded-full border border-emerald-500/30 bg-emerald-950/40 px-2.5 py-0.5 font-medium text-emerald-300">Docker: Active</span>
                        <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-neutral-300">net: none</span>
                        <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-neutral-300">mem: 512m</span>
                        <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-neutral-300">uid: 1000</span>
                      </div>
                    </div>

                    <div className="mb-2 flex items-center justify-between">
                      <span className="text-xs font-medium text-neutral-300">Python Script (Session Workspace)</span>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => setSandboxCode([
                            '# Industrial Telemetry & Tolerance Verification',
                            'sensor_readings = [',
                            '    {"asset": "P-101", "pressure_psi": 145.2, "temp_c": 68.4},',
                            '    {"asset": "P-102", "pressure_psi": 142.8, "temp_c": 71.0},',
                            '    {"asset": "T-900", "pressure_psi": 87.6,  "temp_c": 54.2},',
                            ']',
                            '',
                            'avg_psi = sum(r["pressure_psi"] for r in sensor_readings) / len(sensor_readings)',
                            'max_psi = max(r["pressure_psi"] for r in sensor_readings)',
                            '',
                            'print("=== SOVEREIGN WORKBENCH DOCKER AUDIT ===")',
                            'for r in sensor_readings:',
                            '    asset = r["asset"]',
                            '    psi = r["pressure_psi"]',
                            '    temp = r["temp_c"]',
                            '    status = "ALERT" if psi > 140 else "NORMAL"',
                            '    print(f"[{status}] Asset {asset}: {psi} PSI, {temp} C")',
                            '',
                            'print()',
                            'print(f"Average System Pressure: {avg_psi:.2f} PSI")',
                            'print(f"Peak Monitored Pressure: {max_psi:.2f} PSI")',
                            'print("Docker container execution status: PASS (network=none, 512MB RAM)")',
                          ].join('\n'))}
                          className="rounded-md bg-white/5 px-2.5 py-1 text-[11px] text-neutral-300 hover:bg-white/10"
                        >
                          Telemetry Sample
                        </button>
                        <button
                          type="button"
                          onClick={() => setSandboxCode([
                            '# Engineering Fluid Dynamics: Reynolds Number Calculation',
                            '# Re = (rho * v * D) / mu',
                            'rho = 998.2    # Water density kg/m3',
                            'v = 2.45       # Flow velocity m/s',
                            'D = 0.15       # Pipe diameter meters',
                            'mu = 0.001002  # Dynamic viscosity Pa.s',
                            '',
                            're = (rho * v * D) / mu',
                            'regime = "TURBULENT (Re > 4000)" if re > 4000 else "LAMINAR (Re < 2300)"',
                            'print(f"Calculated Reynolds Number: {re:,.2f}")',
                            'print(f"Flow Regime: {regime}")',
                            'print("Deterministic calculation verified inside container.")',
                          ].join('\n'))}
                          className="rounded-md bg-white/5 px-2.5 py-1 text-[11px] text-neutral-300 hover:bg-white/10"
                        >
                          Reynolds Number
                        </button>
                      </div>
                    </div>

                    <textarea
                      value={sandboxCode}
                      onChange={(e) => setSandboxCode(e.target.value)}
                      rows={11}
                      className="w-full rounded-xl border border-white/10 bg-[#161616] p-3 font-mono text-xs leading-relaxed text-neutral-200 outline-none focus:border-emerald-600"
                      placeholder="Write Python code to execute in isolated Docker container..."
                    />

                    <div className="mt-3 flex items-center justify-between">
                      <button
                        onClick={handleRunSandboxCode}
                        disabled={sandboxBusy}
                        className="flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-lg transition hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <Terminal className="h-3.5 w-3.5" />
                        {sandboxBusy ? 'Running in Docker...' : 'Run in Isolated Docker Container'}
                      </button>
                      <span className="text-[11px] text-neutral-400">Strict fail-closed security boundary</span>
                    </div>

                    {sandboxOutput && (
                      <div className="mt-4">
                        <div className="mb-1 text-[11px] font-medium uppercase tracking-wider text-neutral-400">Container Console Output</div>
                        <pre className="max-h-60 overflow-auto whitespace-pre-wrap rounded-xl border border-white/10 bg-[#0d1117] p-3 font-mono text-xs leading-relaxed text-emerald-300">
                          {sandboxOutput}
                        </pre>
                      </div>
                    )}
                  </div>

                  {/* Deterministic Engineering Calculations & Local Tool Layer */}
                  <div className="flex w-full flex-col gap-5 lg:w-2/5">
                    <div className="rounded-2xl border border-white/10 bg-[#252525] p-5">
                      <h2 className="text-sm font-semibold text-white">Deterministic Engineering Calculations</h2>
                      <p className="mt-1 text-xs text-neutral-400">Exact formula evaluation and unit conversions with SymPy.</p>

                      <div className="mt-4">
                        <label className="block text-xs text-neutral-300">Formula / Expression</label>
                        <input
                          type="text"
                          value={mathExpr}
                          onChange={(e) => setMathExpr(e.target.value)}
                          className="mt-1 w-full rounded-xl border border-white/10 bg-[#171717] p-2.5 text-xs font-mono text-white outline-none focus:border-emerald-600"
                        />
                      </div>

                      <div className="my-3 flex flex-wrap gap-2">
                        {['evaluate', 'simplify', 'solve'].map((operation) => (
                          <button
                            key={operation}
                            type="button"
                            onClick={() => setMathOperation(operation)}
                            className={`rounded-full px-3 py-1 text-xs capitalize ${mathOperation === operation ? 'bg-emerald-700 text-white' : 'bg-white/5 text-neutral-300 hover:bg-white/10'}`}
                          >
                            {operation}
                          </button>
                        ))}
                      </div>

                      <button
                        onClick={handleRunMath}
                        className="rounded-xl bg-white px-4 py-2 text-xs font-semibold text-black transition hover:bg-neutral-200"
                      >
                        Calculate
                      </button>

                      {mathOutput && (
                        <pre className="mt-3 overflow-auto whitespace-pre-wrap rounded-xl border border-emerald-900/40 bg-black/40 p-3 font-mono text-xs text-emerald-200">
                          {mathOutput}
                        </pre>
                      )}
                    </div>

                    {/* Integrated Tool Layer Reference (Slide 10) */}
                    <div className="rounded-2xl border border-white/10 bg-[#252525] p-5">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-300">Local Tool Layer (Slide 10)</h3>
                      <div className="mt-3 space-y-2.5 text-xs text-neutral-300">
                        <div className="flex items-start gap-2">
                          <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">rag_search</span>
                          <span className="text-neutral-400">Qdrant / sqlite vector search with chunk provenance</span>
                        </div>
                        <div className="flex items-start gap-2">
                          <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">code_sandbox</span>
                          <span className="text-neutral-400">Isolated Docker container with network=none & 512MB limit</span>
                        </div>
                        <div className="flex items-start gap-2">
                          <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">doc_gen</span>
                          <span className="text-neutral-400">Multi-format report generator (DOCX, XLSX, PPTX, PDF)</span>
                        </div>
                        <div className="flex items-start gap-2">
                          <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">spreadsheet</span>
                          <span className="text-neutral-400">High-performance AST tabular analytics and column compute</span>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'models' && <ModelManager currentUser={currentUser} />}
            {activeTab === 'vision' && (
              <VisionStudio
                onSendToWorkbench={(visionPrompt) => {
                  setPrompt(visionPrompt)
                  setActiveTab('workbench')
                }}
              />
            )}
            {activeTab === 'assets' && (
              <AssetRegistry
                onInvestigateAsset={(asset) => {
                  setSelectedAssetForInvestigation(asset)
                  setActiveTab('investigation')
                }}
                onRequestApproval={(asset) => {
                  setApprovalActionType('schedule_maintenance_inspection')
                  setApprovalTarget(`${asset.asset_code} (${asset.name})`)
                  setApprovalAction(`Inspect ${asset.asset_code}: health ${asset.health_score}%, status ${asset.status}`)
                  setApprovalEvidence(
                    `Temp: ${asset.temperature_c ?? 'N/A'}°C, Vibration: ${asset.vibration_mms ?? 'N/A'} mm/s, Pressure: ${asset.pressure_psi ?? 'N/A'} psi`
                  )
                  setApprovalArtifact('')
                  setApprovalNotice(null)
                  setShowApprovalModal(true)
                }}
              />
            )}
            {activeTab === 'investigation' && (
              <IncidentInvestigation
                initialAsset={selectedAssetForInvestigation}
                onSubmitApproval={(target, action, evidence) => {
                  setApprovalActionType('publish_engineering_assessment')
                  setApprovalTarget(target)
                  setApprovalAction(action)
                  setApprovalEvidence(evidence)
                  setApprovalArtifact('')
                  setApprovalNotice(null)
                  setShowApprovalModal(true)
                }}
                onOpenWorkbench={(nextPrompt) => {
                  setPrompt(nextPrompt)
                  setActiveTab('workbench')
                }}
              />
            )}
            {activeTab === 'pipeline' && (
              <PipelineInspector
                lastRouteDecision={routeDecision}
                lastTools={liveTools}
                lastCitations={citationDetails}
              />
            )}
            {activeTab === 'observability' && (
              <ObservabilityConsole health={health} ready={ready} currentUser={currentUser} />
            )}
            {activeTab === 'governance' && <GovernanceConsole currentUser={currentUser} />}
            {activeTab === 'approvals' && <ApprovalsConsole currentUser={currentUser} />}
            {activeTab === 'benchmarks' && <BenchmarkDashboard currentUser={currentUser} />}
            {activeTab === 'integrations' && currentUser.role === 'admin' && <IntegrationConsole />}
            </Suspense>
          </main>
        </div>

      )}

      {/* Interactive Citation Inspector Drawer */}
      <CitationInspectorDrawer
        citation={selectedCitation}
        onClose={() => setSelectedCitation(null)}
        onOpenInKnowledgeHub={(documentId, filename, chunkId) => {
          setKnowledgeTarget({ documentId, filename, chunkId })
          setSelectedCitation(null)
          setActiveTab('knowledge')
        }}
      />
      {showArtifactForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !artifactBusy) setShowArtifactForm(false) }}>
          <form onSubmit={(event) => void handleGenerateArtifact(event)} role="dialog" aria-modal="true" aria-labelledby="artifact-form-title" className="w-full max-w-xl rounded-2xl border border-white/10 bg-[#202020] p-5 shadow-2xl">
            <div className="mb-4 flex items-start justify-between gap-4">
              <div><h2 id="artifact-form-title" className="text-lg font-semibold text-white">Create a deliverable</h2><p className="mt-1 text-xs text-neutral-400">This creates a real file in the current session for download.</p></div>
              <button type="button" onClick={() => setShowArtifactForm(false)} disabled={artifactBusy} aria-label="Close" className="rounded-lg px-2 py-1 text-neutral-400 hover:bg-white/10">×</button>
            </div>
            <label className="mb-3 block text-xs text-neutral-300">Format
              <select value={artifactFormat} onChange={(event) => setArtifactFormat(event.target.value as typeof artifactFormat)} className="mt-1.5 w-full rounded-lg border border-white/10 bg-[#303030] p-2.5 text-sm text-white">
                <option value="docx">Word document (.docx)</option><option value="xlsx">Excel workbook (.xlsx)</option><option value="pptx">PowerPoint (.pptx)</option><option value="pdf">PDF document (.pdf)</option>
              </select>
            </label>
            <label className="mb-3 block text-xs text-neutral-300">Title
              <input value={artifactTitle} onChange={(event) => setArtifactTitle(event.target.value)} maxLength={180} required className="mt-1.5 w-full rounded-lg border border-white/10 bg-[#303030] p-2.5 text-sm text-white outline-none focus:border-emerald-600" />
            </label>
            <label className="mb-3 block text-xs text-neutral-300">Content
              <textarea value={artifactContent} onChange={(event) => setArtifactContent(event.target.value)} required rows={8} placeholder={artifactFormat === 'xlsx' ? 'Asset\tPressure\nNS-P101\t145.2 PSI' : 'Enter report content. Add verified source filenames when citing evidence.'} className="mt-1.5 w-full resize-y rounded-lg border border-white/10 bg-[#303030] p-3 text-sm leading-6 text-white outline-none focus:border-emerald-600" />
            </label>
            {artifactFormat === 'xlsx' && <p className="mb-3 text-[11px] text-neutral-400">Use tabs between cells. First line is the header row; each following line becomes one workbook row.</p>}
            {artifactError && <p role="alert" className="mb-3 rounded-lg border border-red-900/70 bg-red-950/40 p-2.5 text-xs text-red-200">{artifactError}</p>}
            <div className="flex justify-end gap-2">
              <button type="button" disabled={artifactBusy} onClick={() => setShowArtifactForm(false)} className="rounded-lg border border-white/10 px-4 py-2 text-sm text-neutral-300 hover:bg-white/5">Cancel</button>
              <button
                type="button"
                disabled={artifactBusy || agentRunning}
                onClick={() => {
                  const aiPrompt = `Generate a ${artifactFormat.toUpperCase()} (.${artifactFormat}) deliverable titled "${artifactTitle.trim() || 'Engineering Report'}" using verified facts from our Knowledge Hub documents.`
                  setShowArtifactForm(false)
                  setActiveTab('workbench')
                  setPrompt(aiPrompt)
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-4 py-2 text-sm font-medium text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Draft Prompt for AI
              </button>
              <button type="submit" disabled={artifactBusy || !artifactTitle.trim() || !artifactContent.trim()} className="rounded-lg bg-white px-4 py-2 text-sm font-medium text-black disabled:opacity-50">{artifactBusy ? 'Generating...' : 'Export manually'}</button>
            </div>
          </form>
        </div>
      )}
      {showApprovalModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !approvalBusy) setShowApprovalModal(false) }}>
          <form
            onSubmit={async (event) => {
              event.preventDefault()
              setApprovalBusy(true)
              try {
                await api.createApproval({
                  session_id: currentSessionId,
                  action_type: approvalActionType,
                  target_resource: approvalTarget.trim(),
                  proposed_action: approvalAction.trim(),
                  evidence_summary: approvalEvidence.trim(),
                  citations: citationDetails,
                  artifact_filename: approvalArtifact || null,
                })
                setShowApprovalModal(false)
                setApprovalNotice('Submitted to Supervisor Approval Queue. Track status in the Approvals tab.')
              } catch (err) {
                setApprovalNotice(err instanceof Error ? err.message : 'Failed to submit approval')
              } finally {
                setApprovalBusy(false)
              }
            }}
            role="dialog"
            aria-modal="true"
            className="w-full max-w-xl rounded-2xl border border-white/10 bg-[#202020] p-5 shadow-2xl space-y-3"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-white">Submit for Supervisor Approval</h2>
                <p className="mt-1 text-xs text-neutral-400">Separates advisory AI findings from authorized operational actions.</p>
              </div>
              <button type="button" onClick={() => setShowApprovalModal(false)} disabled={approvalBusy} className="rounded-lg px-2 py-1 text-neutral-400 hover:bg-white/10">×</button>
            </div>
            <label className="block text-xs text-neutral-300">
              Action Type
              <select value={approvalActionType} onChange={(e) => setApprovalActionType(e.target.value as typeof approvalActionType)} className="mt-1 w-full rounded-lg border border-white/10 bg-[#303030] p-2.5 text-sm text-white">
                <option value="publish_engineering_assessment">Publish official engineering assessment</option>
                <option value="schedule_maintenance_inspection">Schedule maintenance inspection</option>
                <option value="flag_equipment_review">Flag equipment for safety review</option>
              </select>
            </label>
            <label className="block text-xs text-neutral-300">
              Target Equipment / Resource
              <input value={approvalTarget} onChange={(e) => setApprovalTarget(e.target.value)} required className="mt-1 w-full rounded-lg border border-white/10 bg-[#303030] p-2.5 text-sm text-white" />
            </label>
            <label className="block text-xs text-neutral-300">
              Proposed Operational Action
              <input value={approvalAction} onChange={(e) => setApprovalAction(e.target.value)} required className="mt-1 w-full rounded-lg border border-white/10 bg-[#303030] p-2.5 text-sm text-white" />
            </label>
            <label className="block text-xs text-neutral-300">
              Grounded Evidence Summary
              <textarea value={approvalEvidence} onChange={(e) => setApprovalEvidence(e.target.value)} required rows={4} className="mt-1 w-full rounded-lg border border-white/10 bg-[#303030] p-2.5 text-xs text-white" />
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" disabled={approvalBusy} onClick={() => setShowApprovalModal(false)} className="rounded-lg border border-white/10 px-4 py-2 text-sm text-neutral-300 hover:bg-white/5">Cancel</button>
              <button type="submit" disabled={approvalBusy} className="rounded-lg bg-amber-500 px-4 py-2 text-sm font-medium text-black hover:bg-amber-400 disabled:opacity-50">{approvalBusy ? 'Submitting...' : 'Submit Approval Request'}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
export default App
