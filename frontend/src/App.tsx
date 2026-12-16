import { Deliverables } from './components/Deliverables'
import { DatasetChart, metrics, snapshotChart, initialView, type ChartView, type Profile } from './components/DatasetChart'
import { MarkdownRenderer } from './components/MarkdownRenderer'
import React, { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { api } from './api/client'
import type { HealthStatus, User } from './types/auth'
import type { ArtifactInfo, CitationDetail, RouteDecision, ToolResultItem } from './types/workbench'
import {
  Shield,
  Server,
  Search,
  LogOut,
  Cpu,
  Database,
  Terminal,
  FileText,
  Download,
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

const createSessionId = () => 'session_' + crypto.randomUUID()

export const App: React.FC = () => {
  // Auth & System Health
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [ready, setReady] = useState<HealthStatus | null>(null)
  const [currentUser, setCurrentUser] = useState<User | null>(null)
  const [username, setUsername] = useState(['8002','8003'].includes(location.port) ? 'demo' : '')
  const [password, setPassword] = useState('')
  const [loginError, setLoginError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [tempToken, setTempToken] = useState<string | null>(null)
  const [totpCode, setTotpCode] = useState('')

  const [filter, setFilter] = useState('')
  const searchRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && searchRef.current) {
        event.preventDefault()
        searchRef.current.focus()
        searchRef.current.select()
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])
  const matches = (text: string) => text.toLowerCase().includes(filter.trim().toLowerCase())
  const sections = [
    { key: 'files', label: 'Deliverables', icon: FileText, title: 'Deliverables' },
    { key: 'workbench', label: 'Chat', icon: MessageSquare, title: 'Chat' },
    { key: 'overview', label: 'Operations Center', icon: LayoutDashboard, title: 'Operations Center' },
    { key: 'knowledge', label: 'Knowledge Hub', icon: BookOpen, title: 'Knowledge Hub' },
    { key: 'investigation', label: 'Incident Investigation', icon: FileSearch, title: 'Incident Investigation' },
    { key: 'telemetry', label: 'Data and Telemetry', icon: BarChart3, title: 'Data & Telemetry' },
    { key: 'vision', label: 'Vision Inspection', icon: Eye, title: 'Vision & OCR' },
    { key: 'assets', label: 'Asset Registry', icon: Wrench, title: 'Asset Registry' },
    { key: 'sandbox', label: 'Tools and Math', icon: Terminal, title: 'Calculations' },
    { key: 'pipeline', label: 'Pipeline Inspector', icon: GitBranch, title: 'Pipeline Inspector' },
    { key: 'approvals', label: 'Approvals', icon: ShieldCheck, title: 'Approvals' },
    { key: 'models', label: 'Model Manager', icon: Cpu, title: 'Model Manager' },
    { key: 'benchmarks', label: 'Evaluations', icon: Award, title: 'Evaluations' },
    { key: 'observability', label: 'Observability', icon: Activity, title: 'Observability & Audit' },
    { key: 'governance', label: 'Governance', icon: ShieldCheck, title: 'Governance & Access' },
    { key: 'integrations', label: 'Security and integrations', icon: Shield, title: 'Security & integrations' },
  ] as const
  const authorized = sections.filter(item => currentUser?.role === 'admin' || !['models','integrations'].includes(item.key))
  const visibleSections = authorized.filter(item => matches(item.title + ' ' + item.label))
  const groups = [
    {name:'AI Chat', keys:['workbench']},
    {name:'Overview',keys:['overview']},
    {name:'Knowledge Hub',keys:['knowledge']},
    {name:'Workflows & Tasks',keys:['approvals','investigation','assets','pipeline']},
    {name:'Data & Files',keys:['telemetry','vision','sandbox']},
    {name:'Deliverables',keys:['files']},
    {name:'Security & Audit',keys:['observability','benchmarks',...(currentUser?.role==='admin'?[]:['governance'])]},
    ...(currentUser?.role==='admin'?[{name:'Administration',keys:['governance','models','integrations']}]:[])
  ]

  const [activeTab, setActiveTab] = useState<
    | 'files'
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
  const group = groups.find(g=>g.keys.includes(activeTab))
  const controllerRef = useRef<AbortController|null>(null)
  const [chatNotice,setChatNotice] = useState('')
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
  const [approvalSource, setApprovalSource] = useState<{session: string | null; citations: CitationDetail[]}>({session: null, citations: []})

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
  const [sandboxCode, setSandboxCode] = useState('')
  const [canRunCode, setCanRunCode] = useState(false)
  useEffect(() => {
    if (!currentUser) return
    const controller = new AbortController()
    fetch('/api/v1/tools', {headers: {Authorization: 'Bearer ' + api.getToken()}, signal: controller.signal})
      .then(res => res.ok ? res.json() : [])
      .then(tools => setCanRunCode(tools.some((tool: {name:string}) => tool.name === 'code_sandbox')))
      .catch(() => setCanRunCode(false))
    return () => controller.abort()
  }, [currentUser])
  const [sandboxOutput, setSandboxOutput] = useState<string | null>(null)
  const [sandboxBusy, setSandboxBusy] = useState(false)
  // Math & Sandbox Quick Tester
  const [mathExpr, setMathExpr] = useState('')
  const [mathOperation, setMathOperation] = useState('evaluate')
  const [mathOutput, setMathOutput] = useState<string | null>(null)
  const [dataset,setDataset] = useState<Profile|null>(null)
  const [chartView,setChartView] = useState(initialView)
  const [chartStatus,setChartStatus] = useState<string|null>(null)
  const [includeChart,setIncludeChart] = useState(true)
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

  const selection = useRef(0)
  // Restore only the authenticated account from the database.
  useEffect(() => {
    if (!currentUser) {
      setConversations([])
      return
    }
    let cancelled = false
    const request = ++selection.current
    const hydrate = async () => {
      try {
        const remote = await api.listSessions(30)
        if (!cancelled && request === selection.current && remote.length > 0) {
          const mapped: ChatConversation[] = remote.map((s) => ({
            id: s.id,
            title: s.title || 'Investigation',
            messages: [],
          }))
          setConversations(mapped)
          setCurrentSessionId(mapped[0].id)
          const detail = await api.getSessionDetail(mapped[0].id).catch(() => null)
          if (!cancelled && request === selection.current && detail) {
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
            const savedChart = detail.session.chart_state
            if (savedChart?.document_id) {
              const savedView = (savedChart.view as ChartView | undefined) ?? initialView
              setChartView(savedView)
              void api.profileKnowledgeDocument(savedChart.document_id).then((prof) => {
                if (request === selection.current) {
                  setDataset(prof)
                  setIncludeChart(true)
                }
              }).catch(() => undefined)
            }
            void api.listArtifacts(mapped[0].id).then(files=>{if(request===selection.current)setSessionArtifacts(files)}).catch(()=>{if(request===selection.current)setSessionArtifacts([])})
          }
          return
        }
      } catch {
        if (!cancelled) setAgentStatus('Could not load saved conversations. Refresh to retry.')
      }
    }
    void hydrate()
    return () => {
      cancelled = true
    }
  }, [currentUser?.id])

  const updateConversation = (sessionId: string, update: (conversation: ChatConversation) => ChatConversation) => {
    setConversations((previous) => previous.map((conversation) =>
      conversation.id === sessionId ? update(conversation) : conversation,
    ))
  }

  const chartSaveTimerRef = useRef<number | null>(null)
  const selectDataset = (data: Profile | null, nextView?: ChartView, persist: boolean = false) => {
    const resolvedView = nextView ?? initialView
    setDataset(data)
    setChartView(resolvedView)
    setIncludeChart(true)
    setAttachedFile(null)
    setArtifactContent('')
    setChartStatus(null)
    if (persist && currentUser) {
      if (data?.document_id) {
        void api.updateSessionChartState(currentSessionId, {
          document_id: data.document_id,
          filename: data.filename,
          view: resolvedView,
        }).catch(() => undefined)
      } else if (data === null) {
        void api.updateSessionChartState(currentSessionId, {
          document_id: null,
          filename: null,
          view: null,
        }).catch(() => undefined)
      }
    }
  }
  const handleChartViewChange = (nextView: ChartView) => {
    setChartView(nextView)
    if (dataset?.document_id && currentUser) {
      if (chartSaveTimerRef.current) window.clearTimeout(chartSaveTimerRef.current)
      const docId = dataset.document_id
      const fname = dataset.filename
      const sid = currentSessionId
      chartSaveTimerRef.current = window.setTimeout(() => {
        void api.updateSessionChartState(sid, { document_id: docId, filename: fname, view: nextView }).catch(() => undefined)
      }, 300)
    }
  }
  const chartReport = () => {
    if (!dataset) return
    setArtifactFormat('docx')
    setArtifactTitle('Data report')
    setArtifactContent([`Source: ${dataset.filename} | ${dataset.preview.rows.length} preview rows`,
      ...metrics(dataset).map(c=>`${c.name} | min ${c.min} | mean ${Number(c.mean.toPrecision(6))} | max ${c.max}`)].join('\n'))
    setIncludeChart(true)
    setArtifactError(null)
    setShowArtifactForm(true)
  }
  const resetChatContext = () => {
    selection.current++
    setChatNotice('')
    selectDataset(null)
    setActiveTab('workbench')
    setAttachedFile(null)
    setSelectedCitation(null)
    setArtifactContent('')
    setArtifactTitle('Engineering report')
    setArtifactFormat('docx')
    setArtifactError(null)
    setShowArtifactForm(false)
    setApprovalNotice(null)
  }

  const handleNewChat = () => {
    resetChatContext()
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
    if (agentRunning || uploadingAttachment) return
    resetChatContext()
    const request = selection.current
    setCurrentSessionId(conversation.id)
    setPrompt('')
    setSessionArtifacts([])
    setAgentStatus(null)
    setRouteDecision(null)
    setLiveTools([])
    if (conversation.messages.length === 0) {
      void api.getSessionDetail(conversation.id).then((detail) => {
        if (request !== selection.current) return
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
        const savedChart = detail.session.chart_state
        if (savedChart?.document_id) {
          const savedView = (savedChart.view as ChartView | undefined) ?? initialView
          setChartView(savedView)
          void api.profileKnowledgeDocument(savedChart.document_id).then((prof) => {
            if (request === selection.current) {
              setDataset(prof)
              setIncludeChart(true)
            }
          }).catch(() => undefined)
        }
      }).catch(() => { if(request === selection.current) setChatNotice("Could not load this conversation.") })
    } else {
      const lastAnswer = [...conversation.messages].reverse().find((message) => message.role === 'assistant')
      setCitationDetails(lastAnswer?.citations ?? [])
      void api.getSessionDetail(conversation.id).then((detail) => {
        if (request !== selection.current) return
        const savedChart = detail.session.chart_state
        if (savedChart?.document_id) {
          const savedView = (savedChart.view as ChartView | undefined) ?? initialView
          setChartView(savedView)
          void api.profileKnowledgeDocument(savedChart.document_id).then((prof) => {
            if (request === selection.current) {
              setDataset(prof)
              setIncludeChart(true)
            }
          }).catch(() => undefined)
        }
      }).catch(() => undefined)
    }
    void api.listArtifacts(conversation.id).then(files=>{if(request===selection.current)setSessionArtifacts(files)}).catch(()=>{if(request===selection.current)setSessionArtifacts([])})
  }


  const editChat = async (chat:ChatConversation, remove:boolean) => {
    setChatNotice('')
    try {
      if (remove) {
        if (!window.confirm('Delete this conversation history? Generated files will remain available.')) return
        await api.deleteSession(chat.id)
        setConversations(rows=>rows.filter(c=>c.id!==chat.id))
        if(chat.id===currentSessionId) handleNewChat()
      } else {
        const title=window.prompt('Conversation title',chat.title)?.trim()
        if(!title || title===chat.title) return
        if(title.length>200) throw new Error('Use up to 200 characters.')
        const saved=await api.renameSession(chat.id,title)
        updateConversation(chat.id,c=>({...c,title:saved}))
      }
    } catch(e) {setChatNotice(e instanceof Error?e.message:'Could not update the conversation.')}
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
    // Discard in-flight requests, previews and drafts before the next profile signs in.
    window.location.reload()
  }

  // --- Attach & Index File Directly From Chat ---
  const handleChatFileAttach = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    selectDataset(null)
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
      if (job.status !== 'completed' || !job.document_id) {
        setAgentStatus('Indexing is still unconfirmed. Check Knowledge Hub before asking about this file.')
        return
      }
      const docDetail = await api.getKnowledgeDocument(job.document_id)
      const chunkCount = docDetail.total_chunks
      if (docDetail.status !== 'indexed' || !(chunkCount > 0)) {
        throw new Error(docDetail.error_message || 'No searchable text was indexed.')
      }
      if (/\.(csv|xlsx)$/i.test(file.name)) {
        try {
          const prof = await api.profileDataset(file)
          selectDataset({ ...prof, document_id: job.document_id ?? undefined }, initialView, Boolean(job.document_id))
        } catch {
          setChartStatus('Indexed, but chart preview failed. Check the header and numeric columns.')
        }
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
    if (!prompt.trim() || agentRunning || uploadingAttachment) return

    const rawPrompt = prompt.trim()
    let submittedPrompt =
      attachedFile && !rawPrompt.toLowerCase().includes(attachedFile.filename.toLowerCase())
        ? `${rawPrompt} (Refer to '${attachedFile.filename}')`
        : rawPrompt
    if (
      dataset &&
      !submittedPrompt.includes('[Displayed Chart Context:') &&
      !submittedPrompt.includes('already-computed telemetry summary') &&
      /\b(graph|graphs|chart|charts|plot|above|this data|dataset|readings|metric|metrics)\b/i.test(submittedPrompt)
    ) {
      const colSummary = metrics(dataset)
        .slice(0, 6)
        .map((c) => `${c.name}: min=${c.min}, mean=${Number(c.mean.toPrecision(4))}, max=${c.max}`)
        .join('; ')
      submittedPrompt += `\n\n[Displayed Chart Context: file='${dataset.filename}', chart='${chartView.kind}', metric='${chartView.metric || 'normalized top 4'}', rows=${dataset.rows}, stats=(${colSummary})]`
    }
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

    const controller = new AbortController()
    controllerRef.current = controller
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
          } else if (event === 'token_reset') {
            updateConversation(currentSessionId, (conversation) => ({
              ...conversation,
              messages: conversation.messages.map((message) =>
                message.id === assistantMessageId ? { ...message, content: '' } : message,
              ),
            }))
          } else if (event === 'token') {
            const delta = typeof data?.delta === 'string' ? data.delta : ''
            if (delta) {
              setAgentStatus('Streaming response...')
              updateConversation(currentSessionId, (conversation) => ({
                ...conversation,
                messages: conversation.messages.map((message) =>
                  message.id === assistantMessageId
                    ? { ...message, content: message.content + delta }
                    : message,
                ),
              }))
            }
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
        controller.signal,
      )

      // Fetch artifacts generated during task
      await api.listArtifacts(currentSessionId).then(setSessionArtifacts).catch(() =>
        setAgentStatus('Answer received. File list unavailable. Reopen this chat to retry.')
      )
    } catch (err) {
      const errorMessage = controller.signal.aborted ? 'Generation stopped. Review completed tool actions before retrying.' : `I couldn't complete that request: ${err instanceof Error ? err.message : String(err)}`
      setAgentStatus(errorMessage)
      updateConversation(currentSessionId, (conversation) => ({
        ...conversation,
        messages: conversation.messages.map((message) => message.id === assistantMessageId
          ? { ...message, content: errorMessage, citationsVerified: false }
          : message,
        ),
      }))
    } finally {
      controllerRef.current = null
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
      const chart_png = includeChart && dataset && document.querySelector('svg[data-dataset-plot]') ? await snapshotChart() : undefined
      let payload: Parameters<typeof api.generateArtifact>[0]
      if (artifactFormat === 'xlsx') {
        const rows = chart_png && dataset ? [dataset.preview.headers,...dataset.preview.rows].map(row=>row.map(cell=>/^[=+@]/.test(cell)?"'"+cell:cell)) : artifactContent.split(/\r?\n/).filter((line) => line.trim()).map((line) => line.split('\t').map((cell) => cell.trim()))
        const headers = rows.shift() ?? []
        if (headers.length < 1 || rows.length < 1 || rows.some((row) => row.length !== headers.length)) {
          throw new Error('For XLSX, enter tab-separated rows: first line column headers, then one data row per line. Every row must have the same number of columns.')
        }
        payload = {
          format: 'xlsx', session_id: currentSessionId, filename: `${filename}.xlsx`,
          spreadsheet_spec: { chart_png, filename: `${filename}.xlsx`, sheets: [{ name: artifactTitle.trim().slice(0, 31), headers, rows }] },
        }
      } else {
        const outputName = `${filename}.${artifactFormat}`
        const report = { chart_png, title: artifactTitle.trim(), filename: outputName, sections: [{ heading: 'Report', body: artifactContent.trim() }] }
        payload = {
          format: artifactFormat, session_id: currentSessionId, filename: outputName,
          ...(artifactFormat === 'pptx' ? { presentation_spec: report } : { report_spec: report }),
        }
      }
      const created = await api.generateArtifact(payload)
      updateConversation(currentSessionId, (conversation) => conversation.messages.length
        ? conversation
        : { ...conversation, title: created.filename })
      const artifacts = await api.listArtifacts(currentSessionId)
      setSessionArtifacts(artifacts.some((item) => item.filename === created.filename) ? artifacts : [created, ...artifacts])
      setAgentStatus(`Created ${created.filename} (${created.size_bytes.toLocaleString()} bytes). Use its download button to save it.`)
      setShowArtifactForm(false)
      setActiveTab('workbench')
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
      if (res.ok && data.status !== 'error') {
        setMathOutput(data.output || data.result_text || JSON.stringify(data.data, null, 2))
      } else {
        setMathOutput(`Error: ${data.error || data.detail || 'Evaluation failed'}`)
      }
    } catch (err) {
      setMathOutput(`Error: ${err instanceof Error ? err.message : String(err)}`)
    }
  }

  return (
    <div className="h-dvh overflow-hidden w-full bg-black text-white flex flex-col font-sans selection:bg-neutral-800">
      {/* Top Sovereign Navigation Header */}
      <header className="border-b border-neutral-800 bg-neutral-950 px-3 md:px-6 py-3.5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <svg width="38" height="38" viewBox="0 0 44 44" aria-hidden="true" fill="#ffca54">
            <path d="M21 2 27 13 13 40H1Z"/><path fill="#ffdf8e" d="M29 17 42 40H31L24 27Z"/><path d="M20 32H24L28 40H16Z"/>
          </svg>
          <div><h1 className="font-bold tracking-widest">ADAMN</h1>
          <p className="hidden sm:block text-xs text-neutral-400">Sovereign AI Workbench</p></div>
        </div>
        {currentUser && <label className="finder">
          <Search size={16}/><input ref={searchRef} type="search" value={filter} onChange={e => setFilter(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Escape') setFilter('')
              if (e.key === 'Enter') {
                const chat = conversations.find(c => matches(c.title))
                if (visibleSections.length) setActiveTab(visibleSections[0].key)
                else if (chat && !agentRunning && !uploadingAttachment) handleSelectConversation(chat)
                setFilter('')
              }
            }} placeholder="Find tools and recent chats" aria-label="Find tools and recent chats"/><kbd>Ctrl K</kbd>
        </label>}

        {/* Health Monitors & Status */}
        <div className="flex items-center gap-2.5 text-xs font-mono">
          <div className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded bg-neutral-900 border border-neutral-800">
            <Server className="h-3.5 w-3.5 text-neutral-400" />
            <span className="text-neutral-400">API:</span>
            <span className={health?.status === 'ok' ? 'text-emerald-400' : 'text-amber-400'}>
              {health?.status ?? '...'}
            </span>
          </div>

          <div className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded bg-neutral-900 border border-neutral-800">
            <Database className="h-3.5 w-3.5 text-neutral-400" />
            <span className="text-neutral-400">Database:</span>
            <span className={ready?.database === 'ok' ? 'text-emerald-400' : 'text-neutral-500'}>
              {ready?.database ?? 'standby'}
            </span>
          </div>

          <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded bg-neutral-900 border border-neutral-800">
            <Cpu className={`h-3.5 w-3.5 ${ready?.ollama === "ok" ? "text-emerald-400" : "text-amber-400"}`} />
            <span className="text-neutral-400">Ollama:</span>
            <span className={`font-semibold ${ready?.ollama === "ok" ? "text-emerald-400" : "text-amber-400"}`}>{ready?.ollama === "ok" ? "Online" : (ready?.ollama ?? "standby")}</span>
          </div>

          {currentUser ? (
            <div className="flex items-center gap-3 pl-2 border-l border-neutral-800">
              <div className="flex md:hidden items-center gap-2">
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
        <div className="entry">
          <div className="intro">
            <span className="eyebrow">ADAMN / INDUSTRIAL INTELLIGENCE</span>
            <h2>From documents<br/>to <em>decisions.</em></h2>
            <p>Ask questions across your files, inspect sources and create reports with local AI.</p>
          </div>
          <div className="login-panel">
            <Lock size={22} className="text-amber-300 mb-5"/>
            <h2 className="text-2xl font-semibold tracking-tight">Sign in</h2>
            <p className="text-sm text-neutral-400 mt-2 mb-6">{location.port === '8003' ? 'Use your practice profile and saved password.' : location.port === '8002' ? 'Use the password shown in the demo terminal.' : 'Enter your local workbench credentials.'}</p>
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
        <div className="flex min-h-0 flex-1 overflow-hidden bg-[#0e1115]">
          <aside className="flex w-[60px] shrink-0 flex-col border-r border-white/10 bg-[#101419] p-2 md:w-[222px] xl:w-[245px] md:p-3">
            <button
              disabled={agentRunning || uploadingAttachment}
              onClick={handleNewChat}
              aria-label="New chat"
              title="New chat"
              className="mb-5 flex items-center justify-center gap-3 rounded-xl border border-white/10 px-2 py-3 text-sm text-white transition hover:bg-white/5 md:justify-start md:px-3"
            >
              <Plus className="h-4 w-4" />
              <span className="hidden md:inline">New chat</span>
            </button>

            <div className="rail-scroll"><nav className="modules">
              {groups.map(g=>{
                const item=authorized.find(x=>x.key===g.keys[0])
                if(!item || filter.trim()) return null
                const Icon=item.icon
                return <button key={g.name} title={g.name} aria-label={g.keys.length===1?item.label:g.name}
                  aria-current={g===group?'page':undefined} onClick={()=>setActiveTab(item.key)}>
                  <Icon size={17}/><span className="hidden md:inline">{g.name}</span>
                </button>
              })}
              {filter.trim() && visibleSections.map(item=><button key={item.key} onClick={()=>{setActiveTab(item.key);setFilter('')}}>{item.title}</button>)}
              {!visibleSections.length && <p className="text-xs text-neutral-400 p-2">No tools found</p>}
            </nav>
            <div className="mb-2 mt-4 hidden px-3 text-[11px] font-semibold uppercase tracking-wide text-neutral-500 md:block">Recent chats</div>
            {chatNotice && <p role="alert" className="p-2 text-xs text-amber-200">{chatNotice}</p>}
            <div className="hidden space-y-1 md:block">
              {conversations.length === 0 && <p className="px-3 py-2 text-xs text-neutral-500">No conversations yet.</p>}
              {conversations.filter(c => matches(c.title)).map((conversation) => (
                <div key={conversation.id} className="flex items-center">
                <button
                  disabled={agentRunning || uploadingAttachment}
                  onClick={() => {handleSelectConversation(conversation); setFilter('')}}
                  title={conversation.title}
                  className={`flex w-full items-center gap-3 truncate rounded-lg px-3 py-2.5 text-left text-xs transition ${currentSessionId === conversation.id ? 'bg-white/10 text-white' : 'text-neutral-400 hover:bg-white/5 hover:text-neutral-200'}`}
                >
                  <MessageSquare className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">{conversation.title}</span>
                </button>
                {conversation.title!=='New chat' && <details className="relative shrink-0 text-xs">
                  <summary aria-label={'Manage '+conversation.title} className="cursor-pointer list-none p-2">•••</summary>
                  <div className="absolute right-0 z-20 grid rounded-lg border border-white/20 bg-[#151a22] p-2 shadow-xl">
                    <button className="p-2" disabled={agentRunning} onClick={e=>{e.currentTarget.closest('details')?.removeAttribute('open');void editChat(conversation,false)}}>Rename</button>
                    <button className="p-2 text-red-300" disabled={agentRunning} onClick={()=>void editChat(conversation,true)}>Delete</button>
                  </div>
                </details>}
                </div>
              ))}
            </div>

            </div>
            <div className="mt-3 border-t border-white/10 pt-3 hidden md:block">
              <div className="flex items-center gap-3 rounded-lg px-2 py-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-700 text-xs font-semibold text-white">{currentUser.username[0].toUpperCase()}</div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-xs font-medium text-white">{currentUser.username}</div>
                  <div className="text-[10px] uppercase text-neutral-500">{currentUser.role}</div>
                </div>
                <button type="button" className="rounded-lg border border-white/15 px-2 py-1 text-xs text-amber-300 hover:bg-white/10" onClick={handleLogout} aria-label="Switch profile">Switch</button>
              </div>
            </div>
          </aside>

          <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
            {group && group.keys.length>1 && <nav aria-label={group.name+' tools'} className="flex shrink-0 gap-3 overflow-x-auto border-b border-white/10 px-6 py-3">
              {authorized.filter(x=>group.keys.includes(x.key)).map(item=>
                <button key={item.key} aria-label={item.label} aria-current={activeTab===item.key?'page':undefined}
                  className="shrink-0 rounded-lg px-3 py-2 text-sm text-neutral-300 hover:bg-white/5 aria-[current=page]:bg-amber-300/10 aria-[current=page]:text-amber-200"
                  onClick={()=>setActiveTab(item.key)}>{item.title}</button>)}
            </nav>}
            {activeTab==='files' && <Deliverables open={id=>{
              const saved=conversations.find(c=>c.id===id)
              const chat=saved??{id,title:'Saved files',messages:[]}
              if(!saved)setConversations(previous=>[chat,...previous])
              handleSelectConversation(chat)
            }}/>}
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
                  {chartStatus && <p className="mx-auto max-w-3xl p-3 text-xs text-amber-200">{chartStatus}</p>}
                  {currentConversation.messages.length === 0 && !dataset ? (
                    <div className="launch">
                      <div className="text-center">
                        <span className="eyebrow">A D A M N</span>
                        <h2>Ask. Analyze. Create.</h2>
                        <p className="text-sm text-neutral-400">Start with a document, a dataset or a question.</p>
                      </div>
                      <div className="actions">
                        {[
                          {title:'Analyze a file', hint:'Upload and index a source', icon:FileSearch, run:()=>chatFileInputRef.current?.click()},
                          {title:'Plot data', hint:'Explore CSV telemetry', icon:BarChart3, run:()=>setActiveTab('telemetry')},
                          {title:'Investigate', hint:'Check an asset against limits', icon:Activity, run:()=>setActiveTab('investigation')},
                          {title:'Create a report', hint:'Export Word, Excel, slides or PDF', icon:FileText, run:()=>setShowArtifactForm(true)},
                        ].map(({title, hint, icon:Icon, run}) => (
                          <button key={title} onClick={run} disabled={uploadingAttachment}>
                            <Icon size={24}/><strong>{title}</strong><span>{hint}</span>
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
                    <div className="mx-auto max-w-4xl space-y-8 px-5 py-8 sm:px-8">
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
                              message.role === 'assistant' ? (
                                <MarkdownRenderer
                                  content={message.content}
                                  citations={message.citations ?? []}
                                  onSelectCitation={setSelectedCitation}
                                  streaming={agentRunning && index === currentConversation.messages.length - 1}
                                />
                              ) : (
                                <div className="whitespace-pre-wrap break-words text-[15px] leading-7">{message.content}</div>
                              )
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
                            {message.role==='assistant' && message.content && <div className="mt-3 flex gap-4 text-xs text-neutral-400">
                              <button onClick={async e=>{
                                const button=e.currentTarget
                                try {await navigator.clipboard.writeText(message.content);button.textContent='Copied'}
                                catch {button.textContent='Select text to copy'}
                              }}>Copy</button>
                              <button onClick={()=>{
                                const link=document.createElement('a')
                                link.href=URL.createObjectURL(new Blob([message.content],{type:'text/markdown'}))
                                link.download='answer.md'
                                link.click()
                                setTimeout(()=>URL.revokeObjectURL(link.href),10000)
                              }}>Save Markdown</button>
                              {index>0 && <button disabled={agentRunning} onClick={()=>setPrompt(currentConversation.messages[index-1].content)}>Edit prompt</button>}
                            </div>}
                          </div>
                          {message.role === 'user' && <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neutral-600 text-xs font-semibold text-white">{currentUser.username[0].toUpperCase()}</div>}
                        </div>
                      ))}
                      {dataset && <DatasetChart profile={dataset} view={chartView} change={handleChartViewChange} report={chartReport}/>}
                      {sessionArtifacts.length > 0 && (
                        <div className="ml-12 rounded-2xl border border-white/10 bg-white/[0.03] p-4">
                          <div className="mb-3 flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2 text-sm font-medium text-neutral-200"><Download className="h-4 w-4 text-emerald-300" /> Generated files</div>
                            <button
                              type="button"
                              onClick={() => {
                                const lastAssistant = [...currentConversation.messages].reverse().find((m) => m.role === 'assistant')
                                setApprovalTarget(sessionArtifacts[0].filename)
                                setApprovalActionType('publish_engineering_assessment')
                                setApprovalSource({session: currentSessionId, citations: lastAssistant?.citations ?? []})
                                setApprovalAction(`Publish official engineering assessment (${sessionArtifacts[0]?.filename})`)
                                setApprovalEvidence(lastAssistant?.content?.slice(0, 1200) || '')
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
                                <div className="min-w-0"><div className="truncate text-neutral-100">{artifact.filename}</div><div className="mt-0.5 text-neutral-500">{artifact.size_bytes < 1024 ? `${artifact.size_bytes} B` : `${(artifact.size_bytes / 1024).toFixed(1)} KB`}</div></div>
                                <button onClick={() => void handleDownloadArtifact(artifact.filename)} className="shrink-0 rounded-lg border border-white/10 px-3 py-1.5 text-neutral-200 hover:bg-white/10">Download</button>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                <div className="shrink-0 bg-gradient-to-t from-[#0e1115] via-[#0e1115] to-transparent px-4 pb-4 pt-5 sm:px-8 sm:pb-6">
                  <div className="mx-auto max-w-4xl">
                    {agentStatus && <div role="status" className="mb-2 break-words text-xs text-neutral-300">{agentStatus}{agentRunning && routeDecision ? ` | ${routeDecision.role}` : ''}</div>}
                    <div className="composer rounded-2xl border border-amber-300/40 bg-[#181c21] shadow-xl shadow-black/20 focus-within:border-amber-300">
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
                            <button type="button" onClick={() => selectDataset(null, initialView, true)} className="text-neutral-400 hover:text-white">×</button>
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
                        placeholder="Message ADAMN..."
                        aria-label="Message your local workbench"
                        className="max-h-48 min-h-[54px] w-full resize-y bg-transparent px-5 pb-2 pt-4 text-sm leading-6 text-white outline-none placeholder:text-neutral-400"
                      />
                      <div className="flex items-center justify-between gap-3 px-3 pb-3">
                        <div className="flex min-w-0 items-center gap-2">
                          <button type="button" disabled={uploadingAttachment} onClick={() => chatFileInputRef.current?.click()} title="Attach and index a document into Knowledge Hub" aria-label="Attach file" className="flex h-9 w-9 items-center justify-center rounded-full text-neutral-300 transition hover:bg-white/10 disabled:opacity-50"><Paperclip className="h-4 w-4" /><span className="hidden sm:inline">Attach</span></button>
                          <button type="button" onClick={() => {
                            setArtifactError(null)
                            const lastMsg = [...currentConversation.messages].reverse().find((m) => m.role === 'assistant' && m.content.trim())
                            if (dataset) chartReport()
                            if (lastMsg && (!artifactContent.trim() || dataset)) {
                              const cleanBody = lastMsg.content.replace(/\n\n> \[!CAUTION\][\s\S]*$/i, '').trim()
                              setArtifactContent(cleanBody)
                            }
                            setShowArtifactForm(true)
                          }} title="Create a downloadable report or spreadsheet" aria-label="Create a file" className="flex h-9 w-9 items-center justify-center rounded-full text-neutral-300 transition hover:bg-white/10"><FileText className="h-4 w-4" /><span className="hidden sm:inline">Export</span></button>
                          <select value={roleOverride} onChange={(event) => setRoleOverride(event.target.value)} aria-label="Routing mode" className="max-w-[190px] rounded-full border border-white/10 bg-transparent px-3 py-2 text-[11px] text-neutral-300 outline-none hover:bg-white/5">
                            <option value="auto">Auto routing</option>
                            <option value="reasoning">Reasoning model</option>
                            <option value="coding">Coding model</option>
                            <option value="vision">Vision / OCR model</option>
                          </select>

                        </div>
                        <button onClick={() => {
                          if (agentRunning) {
                            controllerRef.current?.abort()
                            void api.cancelAgentTask(currentSessionId)
                          } else {
                            void handleExecuteAgent()
                          }
                        }} disabled={!agentRunning && (uploadingAttachment || !prompt.trim())} aria-label={agentRunning ? 'Stop generation' : 'Send message'} className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-amber-300 text-black transition hover:bg-amber-200 disabled:cursor-not-allowed disabled:bg-neutral-600 disabled:text-neutral-400">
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
                profile={dataset} onProfile={(p) => selectDataset(p, initialView, true)} view={chartView} change={handleChartViewChange} report={chartReport}
                busy={uploadingAttachment || agentRunning} setBusy={setUploadingAttachment} status={chartStatus} setStatus={setChartStatus}
                onSendToAI={(analysisPrompt) => {
                  setPrompt(analysisPrompt)
                  setActiveTab('workbench')
                }}
              />
            )}

            {activeTab === 'sandbox' && (
              <div className="flex-1 overflow-y-auto p-6">
                <div className="mx-auto flex max-w-3xl flex-col gap-5">
                  {canRunCode && <details className="order-last rounded-2xl border border-white/10 bg-[#202020] p-5">
                    <summary className="cursor-pointer font-medium">Advanced &middot; Run Python in Docker</summary>
                    <p className="my-3 text-sm text-neutral-400">Requires the local Docker engine and configured image. Runs are blocked if either is unavailable.</p>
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
                        disabled={sandboxBusy || !sandboxCode.trim()}
                        className="flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-lg transition hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <Terminal className="h-3.5 w-3.5" />
                        {sandboxBusy ? 'Running in Docker...' : 'Run in Isolated Docker Container'}
                      </button>
                      <span className="text-[11px] text-neutral-400">Python standard library</span>
                    </div>

                    {sandboxOutput && (
                      <div className="mt-4">
                        <div className="mb-1 text-[11px] font-medium uppercase tracking-wider text-neutral-400">Container Console Output</div>
                        <pre className="max-h-60 overflow-auto whitespace-pre-wrap rounded-xl border border-white/10 bg-[#0d1117] p-3 font-mono text-xs leading-relaxed text-emerald-300">
                          {sandboxOutput}
                        </pre>
                      </div>
                    )}
                  </details>}
                  <div>
                    <div className="rounded-2xl border border-white/10 bg-[#202020] p-5">
                      <h2 className="text-sm font-semibold text-white">Calculations</h2>
                      <p className="mt-1 text-xs text-neutral-400">Evaluate a formula, simplify an expression or solve for x.</p>

                      <div className="mt-4">
                        <label className="block text-xs text-neutral-300">Formula / Expression</label>
                        <input
                          type="text"
                          aria-label="Formula" placeholder="e.g. (79.4 - 57.2) / 57.2 * 100"
                          value={mathExpr}
                          onChange={(e) => setMathExpr(e.target.value)}
                          className="mt-1 w-full rounded-xl border border-white/10 bg-[#101419] p-2.5 text-xs font-mono text-white outline-none focus:border-emerald-600"
                        />
                      </div>

                      <div className="my-3 flex flex-wrap gap-2">
                        {['evaluate', 'simplify', 'solve', 'differentiate', 'integrate'].map((operation) => (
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

                  </div>
                </div>
              </div>
            )}

            {activeTab === 'models' && currentUser.role==='admin' && <ModelManager currentUser={currentUser} />}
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
                  setApprovalSource({session: null, citations: []})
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
                onSubmitApproval={(target, action, evidence, session, citations) => {
                  setApprovalSource({session, citations})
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
          <form onSubmit={(event) => void handleGenerateArtifact(event)} role="dialog" aria-modal="true" aria-labelledby="artifact-form-title" className="max-h-[92vh] overflow-y-auto w-full max-w-xl rounded-2xl border border-white/10 bg-[#202020] p-5 shadow-2xl">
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
            {dataset && metrics(dataset).length>0 && <label className="mb-3 flex items-center gap-2 text-xs text-amber-200">
              <input type="checkbox" checked={includeChart} onChange={e=>setIncludeChart(e.target.checked)}/>
              Include current {chartView.kind.toLowerCase()} chart from {dataset.filename}
            </label>}
            <label className="mb-3 block text-xs text-neutral-300">Content
              {dataset && includeChart && artifactFormat==='xlsx' ? <p className="mt-2">Excel includes preview rows and a separate chart sheet.</p> :
              <textarea value={artifactContent} onChange={(event) => setArtifactContent(event.target.value)} required rows={8} placeholder={artifactFormat === 'xlsx' ? 'Asset\tPressure\nNS-P101\t145.2 PSI' : 'Enter report content. Add verified source filenames when citing evidence.'} className="mt-1.5 w-full resize-y rounded-lg border border-white/10 bg-[#303030] p-3 text-sm leading-6 text-white outline-none focus:border-emerald-600" />}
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
                  session_id: approvalSource.session,
                  action_type: approvalActionType,
                  target_resource: approvalTarget.trim(),
                  proposed_action: approvalAction.trim(),
                  evidence_summary: approvalEvidence.trim(),
                  citations: approvalSource.citations,
                  artifact_filename: approvalArtifact || null,
                })
                setShowApprovalModal(false)
                setApprovalNotice(null)
                setActiveTab('approvals')
              } catch (err) {
                setApprovalNotice(err instanceof Error ? err.message : 'Failed to submit approval')
              } finally {
                setApprovalBusy(false)
              }
            }}
            role="dialog"
            aria-modal="true"
            className="max-h-[92vh] overflow-y-auto w-full max-w-xl rounded-2xl border border-white/10 bg-[#202020] p-5 shadow-2xl space-y-3"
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
              {approvalNotice && <p role="alert" className="text-xs text-red-300">{approvalNotice}</p>}
              <button type="submit" disabled={approvalBusy} className="rounded-lg bg-amber-500 px-4 py-2 text-sm font-medium text-black hover:bg-amber-400 disabled:opacity-50">{approvalBusy ? 'Submitting...' : 'Submit Approval Request'}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
export default App
