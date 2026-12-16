import type { HealthStatus, TokenResponse, User } from '../types/auth'
import type { AgentRunResponse, ArtifactInfo, CitationDetail, KnowledgeDoc, RouteDecision, SearchResult, ToolResultItem } from '../types/workbench'
import type {
  BenchmarkCase,
  BenchmarkProgress,
  BenchmarkRunDetail,
  BenchmarkRunSummary,
} from '../types/benchmarks'
import type {
  ChunkDetail,
  ChunkListResponse,
  CollectionSummary,
  DocumentDetail,
  ReindexStatusResponse,
  SearchResponse,
} from '../types/knowledge'

class ApiClient {
  private token: string | null = null

  constructor() {
    this.token = sessionStorage.getItem('sovereign_access_token')
  }

  setToken(token: string | null): void {
    this.token = token
    if (token) {
      sessionStorage.setItem('sovereign_access_token', token)
    } else {
      sessionStorage.removeItem('sovereign_access_token')
      sessionStorage.removeItem('sovereign_refresh_token')
    }
  }

  getToken(): string | null {
    return this.token
  }

  private getHeaders(): HeadersInit {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
    }
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`
    }
    return headers
  }

  async checkHealth(): Promise<HealthStatus> {
    try {
      const res = await fetch('/health')
      if (!res.ok) return { status: 'unreachable' }
      return await res.json()
    } catch {
      return { status: 'unreachable' }
    }
  }

  async checkReady(): Promise<HealthStatus> {
    try {
      const res = await fetch('/ready')
      if (!res.ok) return { status: 'not_ready', database: 'unreachable' }
      return await res.json()
    } catch {
      return { status: 'not_ready', database: 'unreachable' }
    }
  }

  async login(username: string, password: string): Promise<TokenResponse> {
    let res: Response
    try {
      res = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })
    } catch {
      throw new Error('Connection refused: Backend API is starting or unreachable. Please retry in a moment.')
    }
    if (!res.ok) {
      const err: unknown = await res.json().catch(() => null)
      const detail =
        typeof err === 'object' && err !== null && 'detail' in err && typeof err.detail === 'string'
          ? err.detail
          : null
      if (detail) throw new Error(detail)
      if (res.status === 401 || res.status === 403) {
        throw new Error('Invalid username or password.')
      }
      if (res.status >= 500) {
        throw new Error(`Backend service error (HTTP ${res.status}). Check that the API server is running and the frontend proxy targets it.`)
      }
      throw new Error(`Authentication request failed (HTTP ${res.status}).`)
    }
    const data: TokenResponse = await res.json()
    if (data.access_token) {
      this.setToken(data.access_token)
      sessionStorage.setItem("sovereign_refresh_token", data.refresh_token)
    }
    return data
  }

  async getMe(): Promise<User> {
    const res = await fetch('/api/v1/auth/me', {
      headers: this.getHeaders(),
    })
    if (!res.ok) {
      throw new Error('Failed to fetch user profile')
    }
    return res.json()
  }

  async logout(): Promise<void> {
    const refresh = sessionStorage.getItem('sovereign_refresh_token')
    const headers = this.getHeaders()
    this.setToken(null)
    if (refresh) {
      await fetch('/api/v1/auth/logout', {
        method: 'POST', headers, body: JSON.stringify({ refresh_token: refresh }),
        signal: AbortSignal.timeout(4000),
      }).catch(() => undefined)
    }
  }

  // --- Agent Execution ---
  async runAgentTask(
    prompt: string,
    roleOverride?: string,
    sessionId?: string,
    maxIterations: number = 8,
  ): Promise<AgentRunResponse> {
    const res = await fetch('/api/v1/agent/run', {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({
        prompt,
        role_override: roleOverride || undefined,
        session_id: sessionId || undefined,
        max_iterations: maxIterations,
      }),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Agent task failed' }))
      throw new Error(err.detail || 'Agent task failed')
    }
    return res.json()
  }

  async streamAgentTask(
    prompt: string,
    onEvent: (event: string, data: any) => void,
    roleOverride?: string,
    sessionId?: string,
    signal?: AbortSignal,
  ): Promise<void> {
    const res = await fetch('/api/v1/agent/stream', {
      signal,
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({
        prompt,
        role_override: roleOverride || undefined,
        session_id: sessionId || undefined,
      }),
    })

    if (!res.ok || !res.body) {
      throw new Error('Failed to initiate agent stream')
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    let streamCompleted = false
    // The event header and payload may arrive in separate network reads.
    let currentEvent = 'message'

    while (!streamCompleted) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('event: ')) {
          currentEvent = line.slice(7).trim()
        } else if (line.startsWith('data: ')) {
          const rawData = line.slice(6).trim()
          let parsed
          try { parsed = JSON.parse(rawData) } catch {
            throw new Error('Invalid response from the agent stream')
          }
          if (currentEvent === 'error') throw new Error(parsed?.error || parsed?.detail || 'The agent stream reported an error')
          if (currentEvent === 'done' && !parsed?.response?.trim()) throw new Error('The agent returned no answer')
          onEvent(currentEvent, parsed)
          if (currentEvent === 'done') {
            streamCompleted = true
            break
          }
          currentEvent = 'message'
        }
      }
      if (streamCompleted) {
        await reader.cancel()
        break
      }
    }
    if (!streamCompleted) throw new Error('The agent stream closed before returning a final result')
  }

  async cancelAgentTask(sessionId: string): Promise<void> {
    await fetch('/api/v1/agent/cancel', {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({ session_id: sessionId }),
    }).catch(() => undefined)
  }

  // --- Knowledge & RAG ---
  async uploadDocument(file: File, collectionId: string = 'default'): Promise<any> {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('collection_id', collectionId)

    const headers: Record<string, string> = {}
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`
    }

    const res = await fetch('/api/v1/knowledge/upload', {
      method: 'POST',
      headers,
      body: formData,
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Upload failed' }))
      throw new Error(err.detail || 'Failed to upload document')
    }
    return res.json()
  }

  async searchKnowledge(query: string, topK: number = 4, collectionId?: string): Promise<SearchResult[]> {
    const res = await fetch('/api/v1/knowledge/search', {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({ query, top_k: topK, collection_id: collectionId }),
    })
    if (!res.ok) {
      throw new Error('Knowledge search failed')
    }
    const data = await res.json()
    return data.results || []
  }

  async listDocuments(collectionId?: string): Promise<KnowledgeDoc[]> {
    const url = collectionId
      ? `/api/v1/knowledge/documents?collection_id=${encodeURIComponent(collectionId)}`
      : '/api/v1/knowledge/documents'
    const res = await fetch(url, { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Failed to list documents')
    return res.json()
  }

  // --- Knowledge Hub & Collections ---
  async listCollections(): Promise<CollectionSummary[]> {
    const res = await fetch('/api/v1/knowledge/collections', { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Failed to list collections')
    return res.json()
  }

  async createCollection(name: string, description: string = ''): Promise<CollectionSummary> {
    const res = await fetch('/api/v1/knowledge/collections', {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({ name, description }),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to create collection' }))
      throw new Error(err.detail || 'Failed to create collection')
    }
    return res.json()
  }

  async updateCollection(name: string, newName?: string, description?: string): Promise<CollectionSummary> {
    const res = await fetch(`/api/v1/knowledge/collections/${encodeURIComponent(name)}`, {
      method: 'PATCH',
      headers: this.getHeaders(),
      body: JSON.stringify({ name: newName || undefined, description: description !== undefined ? description : undefined }),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to update collection' }))
      throw new Error(err.detail || 'Failed to update collection')
    }
    return res.json()
  }

  async deleteCollection(name: string, reassignTo?: string, deleteDocuments: boolean = false): Promise<void> {
    const params = new URLSearchParams()
    if (reassignTo) params.append('reassign_to', reassignTo)
    if (deleteDocuments) params.append('delete_documents', 'true')
    const qs = params.toString() ? `?${params.toString()}` : ''

    const res = await fetch(`/api/v1/knowledge/collections/${encodeURIComponent(name)}${qs}`, {
      method: 'DELETE',
      headers: this.getHeaders(),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to delete collection' }))
      throw new Error(err.detail || 'Failed to delete collection')
    }
  }

  async listKnowledgeDocuments(collectionId?: string): Promise<DocumentDetail[]> {
    const url = collectionId
      ? `/api/v1/knowledge/documents?collection_id=${encodeURIComponent(collectionId)}`
      : '/api/v1/knowledge/documents'
    const res = await fetch(url, { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Failed to list documents')
    return res.json()
  }

  async getKnowledgeDocument(docId: string): Promise<DocumentDetail> {
    const res = await fetch(`/api/v1/knowledge/documents/${encodeURIComponent(docId)}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to fetch document details')
    return res.json()
  }

  async reassignDocument(docId: string, collectionId: string): Promise<DocumentDetail> {
    const res = await fetch(`/api/v1/knowledge/documents/${encodeURIComponent(docId)}`, {
      method: 'PATCH',
      headers: this.getHeaders(),
      body: JSON.stringify({ collection_id: collectionId }),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to reassign document' }))
      throw new Error(err.detail || 'Failed to reassign document')
    }
    return res.json()
  }

  async deleteDocument(docId: string): Promise<void> {
    const res = await fetch(`/api/v1/knowledge/documents/${encodeURIComponent(docId)}`, {
      method: 'DELETE',
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to delete document')
  }

  async listDocumentChunks(
    docId: string,
    page: number = 1,
    pageSize: number = 20,
    sectionType?: string,
    search?: string
  ): Promise<ChunkListResponse> {
    const params = new URLSearchParams({
      page: page.toString(),
      page_size: pageSize.toString(),
    })
    if (sectionType) params.append('section_type', sectionType)
    if (search) params.append('search', search)

    const res = await fetch(`/api/v1/knowledge/documents/${encodeURIComponent(docId)}/chunks?${params.toString()}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to fetch document chunks')
    return res.json()
  }

  async getChunkDetail(chunkId: string): Promise<ChunkDetail> {
    const res = await fetch(`/api/v1/knowledge/chunks/${encodeURIComponent(chunkId)}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to fetch chunk details')
    return res.json()
  }

  async triggerReindex(docId: string, sync: boolean = false): Promise<ReindexStatusResponse> {
    const res = await fetch(`/api/v1/knowledge/documents/${encodeURIComponent(docId)}/reindex?sync=${sync}`, {
      method: 'POST',
      headers: this.getHeaders(),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to trigger re-index' }))
      throw new Error(err.detail || 'Failed to trigger re-index')
    }
    return res.json()
  }

  async getReindexStatus(docId: string): Promise<ReindexStatusResponse> {
    const res = await fetch(`/api/v1/knowledge/documents/${encodeURIComponent(docId)}/reindex-status`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to get re-index status')
    return res.json()
  }

  async searchKnowledgeWithBreakdown(
    query: string,
    topK: number = 5,
    collectionId?: string,
    minSimilarity: number = 0.35
  ): Promise<SearchResponse> {
    const res = await fetch('/api/v1/knowledge/search', {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({
        query,
        top_k: topK,
        collection_id: collectionId || undefined,
        min_similarity: minSimilarity,
      }),
    })
    if (!res.ok) throw new Error('Knowledge search failed')
    return res.json()
  }

  // --- Artifacts ---
  async myDeliverables(): Promise<ArtifactInfo[]> {
    const res = await fetch('/api/v1/artifacts', {headers: this.getHeaders()})
    if (!res.ok) throw new Error('Unable to load your files.')
    return res.json()
  }

  async listArtifacts(sessionId: string): Promise<ArtifactInfo[]> {
    const res = await fetch(`/api/v1/artifacts/${encodeURIComponent(sessionId)}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) return []
    return res.json()
  }

  async downloadArtifact(sessionId: string, filename: string): Promise<Blob> {
    const encodedPath = filename.split('/').map(encodeURIComponent).join('/')
    const res = await fetch(`/api/v1/artifacts/${encodeURIComponent(sessionId)}/${encodedPath}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Download failed' }))
      throw new Error(err.detail || 'Download failed')
    }
    return res.blob()
  }

  async deleteArtifact(sessionId: string, filename: string): Promise<void> {
    const encodedPath = filename.split('/').map(encodeURIComponent).join('/')
    const res = await fetch(`/api/v1/artifacts/${encodeURIComponent(sessionId)}/${encodedPath}`, {
      method: 'DELETE',
      headers: this.getHeaders(),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Delete failed' }))
      throw new Error(err.detail || 'Delete failed')
    }
  }

  async generateArtifact(payload: {
    format: 'docx' | 'xlsx' | 'pptx' | 'pdf'
    session_id: string
    filename: string
    report_spec?: { chart_png?: string; title: string; filename?: string; sections: Array<{ heading?: string; body: string }> }
    presentation_spec?: { chart_png?: string; title: string; filename?: string; sections: Array<{ heading?: string; body: string }> }
    spreadsheet_spec?: { chart_png?: string; filename: string; sheets: Array<{ name: string; headers: string[]; rows: string[][] }> }
  }): Promise<ArtifactInfo> {
    const res = await fetch('/api/v1/artifacts/generate', {
      method: 'POST',
      headers: { ...this.getHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    const data = await res.json().catch(() => ({ detail: 'Artifact generation failed' }))
    if (!res.ok) {
      const detail = data.detail
      const message = Array.isArray(detail)
        ? detail.map((item: { loc?: unknown[]; msg?: string }) => `${Array.isArray(item.loc) ? item.loc.join('.') + ': ' : ''}${item.msg || JSON.stringify(item)}`).join('; ')
        : typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : 'Artifact generation failed'
      throw new Error(message)
    }
    return data
  }

  // --- Benchmarks & Evaluation ---
  async getBenchmarkScenarios(): Promise<BenchmarkCase[]> {
    const res = await fetch('/api/v1/benchmarks/scenarios', {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to load benchmark scenarios')
    return res.json()
  }

  async getLatestBenchmark(): Promise<BenchmarkRunDetail> {
    const res = await fetch('/api/v1/benchmarks/latest', {
      headers: this.getHeaders(),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to fetch latest benchmark' }))
      throw new Error(err.detail || 'Failed to fetch latest benchmark')
    }
    return res.json()
  }

  async getBenchmarkHistory(): Promise<BenchmarkRunSummary[]> {
    const res = await fetch('/api/v1/benchmarks/history', {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to fetch benchmark history')
    return res.json()
  }

  async getBenchmarkRun(runId: string): Promise<BenchmarkRunDetail> {
    const res = await fetch(`/api/v1/benchmarks/runs/${encodeURIComponent(runId)}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to fetch benchmark run details')
    return res.json()
  }

  async triggerBenchmark(payload: { category?: string; mock?: boolean }): Promise<{ run_id: string; status: string; message: string }> {
    const res = await fetch('/api/v1/benchmarks/run', {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify(payload),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to trigger benchmark run' }))
      throw new Error(err.detail || 'Failed to trigger benchmark run')
    }
    return res.json()
  }

  async getBenchmarkProgress(runId: string): Promise<BenchmarkProgress> {
    const res = await fetch(`/api/v1/benchmarks/progress/${encodeURIComponent(runId)}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to fetch benchmark progress')
    return res.json()
  }

  // --- Persistent Sessions ---
  async listSessions(limit: number = 30): Promise<Array<{
    id: string
    user_id: string
    title: string
    chart_state?: { document_id?: string | null; filename?: string | null; view?: any } | null
    created_at: string
    updated_at: string
  }>> {
    const res = await fetch(`/api/v1/sessions?limit=${limit}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) return []
    return res.json()
  }

  async getSessionDetail(sessionId: string): Promise<{
    session: {
      id: string
      user_id: string
      title: string
      chart_state?: { document_id?: string | null; filename?: string | null; view?: any } | null
      created_at: string
      updated_at: string
    }
    messages: Array<{
      id: string
      role: 'user' | 'assistant'
      content: string
      model_used?: string | null
      duration_ms?: number | null
      route_decision?: RouteDecision | null
      tool_results?: ToolResultItem[] | null
      citations?: CitationDetail[] | null
      citations_verified?: boolean | null
      artifacts?: ArtifactInfo[] | null
      created_at: string
    }>
  }> {
    const res = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to load session' }))
      throw new Error(err.detail || 'Failed to load session')
    }
    return res.json()
  }

  async listIngestionJobs(limit: number = 20): Promise<Array<{
    id: string
    document_id: string | null
    filename: string
    collection_id: string
    status: string
    progress_pct: number
    stage: string
    error_message: string | null
    created_at: string
    updated_at: string
  }>> {
    const res = await fetch(`/api/v1/knowledge/jobs?limit=${limit}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) return []
    return res.json()
  }

  async retryIngestionJob(jobId: string): Promise<{
    id: string
    document_id: string | null
    filename: string
    status: string
    progress_pct: number
    stage: string
    error_message: string | null
  }> {
    const headers: Record<string, string> = {}
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`
    const res = await fetch(`/api/v1/knowledge/jobs/${encodeURIComponent(jobId)}/retry`, {
      method: 'POST',
      headers,
    })
    const data = await res.json().catch(() => ({ detail: 'Failed to retry job' }))
    if (!res.ok) throw new Error(data.detail || 'Failed to retry job')
    return data
  }

  async uploadDocumentAsync(file: File, collectionId: string = 'default'): Promise<{
    id: string
    document_id: string | null
    filename: string
    status: string
    progress_pct: number
    stage: string
    error_message: string | null
  }> {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('collection_id', collectionId)
    const headers: Record<string, string> = {}
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`
    const res = await fetch('/api/v1/knowledge/upload-async', {
      method: 'POST',
      headers,
      body: formData,
    })
    const data = await res.json().catch(() => ({ detail: 'Upload failed' }))
    if (!res.ok) throw new Error(data.detail || 'Upload failed')
    return data
  }

  async getIngestionJob(jobId: string): Promise<{
    id: string
    document_id: string | null
    filename: string
    status: string
    progress_pct: number
    stage: string
    error_message: string | null
  }> {
    const res = await fetch(`/api/v1/knowledge/jobs/${encodeURIComponent(jobId)}`, {
      headers: this.getHeaders(),
    })
    const data = await res.json().catch(() => ({ detail: 'Failed to fetch job' }))
    if (!res.ok) throw new Error(data.detail || 'Failed to fetch job')
    return data
  }

  async renameSession(id:string,title:string) {
    const response = await fetch('/api/v1/sessions/'+encodeURIComponent(id), {
      method:'PATCH', headers:this.getHeaders(), body:JSON.stringify({title})
    })
    if (!response.ok) throw new Error('Could not rename the saved conversation.')
    return (await response.json()).title as string
  }

  async deleteSession(sessionId: string): Promise<void> {
    const res = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}`, {
      method: 'DELETE',
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to delete session')
  }

  async updateSessionChartState(
    sessionId: string,
    payload: { document_id: string | null; filename: string | null; view: any | null },
  ): Promise<void> {
    const res = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/chart-state`, {
      method: 'PATCH',
      headers: this.getHeaders(),
      body: JSON.stringify(payload),
    })
    if (!res.ok) throw new Error('Failed to save chart state')
  }

  // --- Human Approvals ---
  async listApprovals(statusFilter?: 'pending' | 'approved' | 'rejected'): Promise<Array<{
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
  }>> {
    const qs = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : ''
    const res = await fetch(`/api/v1/approvals${qs}`, {
      headers: this.getHeaders(),
    })
    if (!res.ok) throw new Error('Failed to fetch approvals')
    return res.json()
  }

  async createApproval(payload: {
    session_id?: string | null
    action_type: 'publish_engineering_assessment' | 'schedule_maintenance_inspection' | 'flag_equipment_review'
    target_resource: string
    proposed_action: string
    evidence_summary: string
    citations?: CitationDetail[] | null
    artifact_filename?: string | null
  }): Promise<{
    id: string
    status: string
    target_resource: string
    proposed_action: string
  }> {
    const res = await fetch('/api/v1/approvals', {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify(payload),
    })
    const data = await res.json().catch(() => ({ detail: 'Failed to submit approval' }))
    if (!res.ok) throw new Error(data.detail || 'Failed to submit approval')
    return data
  }

  async decideApproval(
    approvalId: string,
    decision: 'approved' | 'rejected',
    comment: string = ''
  ): Promise<{
    id: string
    status: 'approved' | 'rejected'
    reviewer_username: string | null
    reviewer_comment: string | null
    authorization_digest: string | null
    decided_at: string | null
  }> {
    const res = await fetch(`/api/v1/approvals/${encodeURIComponent(approvalId)}/decide`, {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({ decision, comment }),
    })
    const data = await res.json().catch(() => ({ detail: 'Failed to record decision' }))
    if (!res.ok) throw new Error(data.detail || 'Failed to record decision')
    return data
  }
  // --- ADAMN modules ---
  async verify2fa(tempToken: string, totpCode: string): Promise<TokenResponse> {
    const res = await fetch('/api/v1/auth/2fa/verify', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ temp_token: tempToken, totp_code: totpCode }),
    })
    const data = await res.json().catch(() => ({ detail: '2FA verification failed' }))
    if (!res.ok) throw new Error(data.detail || '2FA verification failed')
    if (data.access_token) {
      this.setToken(data.access_token)
      sessionStorage.setItem("sovereign_refresh_token", data.refresh_token)
    }
    return data
  }

  async dashboardSummary(): Promise<any> {
    const res = await fetch('/api/v1/dashboard/summary', { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Dashboard summary failed')
    return res.json()
  }

  async profileDataset(file: File): Promise<any> {
    const formData = new FormData()
    formData.append('file', file)
    const headers: Record<string, string> = {}
    if (this.token) headers['Authorization'] = `Bearer ${this.token}`
    const res = await fetch('/api/v1/analytics/profile', { method: 'POST', headers, body: formData })
    const data = await res.json().catch(() => ({ detail: 'Dataset profiling failed' }))
    if (!res.ok) throw new Error(data.detail || 'Dataset profiling failed')
    return data
  }

  async profileKnowledgeDocument(docId: string): Promise<any> {
    const res = await fetch(`/api/v1/analytics/profile-document/${encodeURIComponent(docId)}`, {
      method: 'POST',
      headers: this.getHeaders(),
    })
    const data = await res.json().catch(() => ({ detail: 'Dataset profiling failed' }))
    if (!res.ok) throw new Error(data.detail || 'Dataset profiling failed')
    return data
  }

  async seedDemoAssets(): Promise<any> {
    const res = await fetch('/api/v1/assets/seed-demo', { method: 'POST', headers: this.getHeaders() })
    const data = await res.json().catch(() => ({ detail: 'Seed failed' }))
    if (!res.ok) throw new Error(data.detail || 'Seed failed')
    return data
  }

  async assetRisk(assetId: string): Promise<any> {
    const res = await fetch(`/api/v1/assets/${assetId}/risk`, { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Risk assessment failed')
    return res.json()
  }

  async createInvestigation(payload: any): Promise<any> {
    const res = await fetch('/api/v1/investigations', {
      method: 'POST', headers: this.getHeaders(), body: JSON.stringify(payload),
    })
    const data = await res.json().catch(() => ({ detail: 'Save investigation failed' }))
    if (!res.ok) throw new Error(data.detail || 'Save investigation failed')
    return data
  }

  async listInvestigations(): Promise<any[]> {
    const res = await fetch('/api/v1/investigations', { headers: this.getHeaders() })
    if (!res.ok) return []
    return res.json()
  }

  async exportInvestigationMd(invId: string): Promise<Blob> {
    const res = await fetch(`/api/v1/investigations/${invId}/export.md`, { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Export failed')
    return res.blob()
  }

  async exportInvestigation(invId: string, fmt: 'docx' | 'pdf'): Promise<Blob> {
    const res = await fetch(`/api/v1/investigations/${invId}/export.${fmt}`, { headers: this.getHeaders() })
    if (!res.ok) throw new Error(`Export (${fmt}) failed`)
    return res.blob()
  }

  async verifyVisionInspection(inspectionId: string, verified: boolean): Promise<any> {
    const res = await fetch(`/api/v1/knowledge/vision-inspections/${inspectionId}/verify`, {
      method: 'PATCH', headers: this.getHeaders(), body: JSON.stringify({ verified }),
    })
    const data = await res.json().catch(() => ({ detail: 'Verification update failed' }))
    if (!res.ok) throw new Error(data.detail || 'Verification update failed')
    return data
  }

  async listWorkspaces(): Promise<any[]> {
    const res = await fetch('/api/v1/workspaces', { headers: this.getHeaders() })
    if (!res.ok) return []
    return res.json()
  }

  async createWorkspace(name: string): Promise<any> {
    const res = await fetch('/api/v1/workspaces', {
      method: 'POST', headers: this.getHeaders(), body: JSON.stringify({ name }),
    })
    const data = await res.json().catch(() => ({ detail: 'Create workspace failed' }))
    if (!res.ok) throw new Error(data.detail || 'Create workspace failed')
    return data
  }

  async addWorkspaceMember(workspaceId: string, userId: string, role: string = 'member'): Promise<any> {
    const res = await fetch(`/api/v1/workspaces/${workspaceId}/members`, {
      method: 'POST', headers: this.getHeaders(), body: JSON.stringify({ user_id: userId, role }),
    })
    const data = await res.json().catch(() => ({ detail: 'Add member failed' }))
    if (!res.ok) throw new Error(data.detail || 'Add member failed')
    return data
  }

  async totpSetup(): Promise<{ provisioning_uri: string; qr_code_base64: string }> {
    const res = await fetch('/api/v1/auth/2fa/setup', { headers: this.getHeaders() })
    const data = await res.json().catch(() => ({ detail: '2FA setup failed' }))
    if (!res.ok) throw new Error(data.detail || '2FA setup failed')
    return data
  }

  async totpEnable(code: string): Promise<void> {
    const res = await fetch('/api/v1/auth/2fa/enable', {
      method: 'POST', headers: this.getHeaders(), body: JSON.stringify({ totp_code: code }),
    })
    if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '2FA enable failed') }
  }

  async totpDisable(code: string): Promise<void> {
    const res = await fetch('/api/v1/auth/2fa/disable', {
      method: 'POST', headers: this.getHeaders(), body: JSON.stringify({ totp_code: code }),
    })
    if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.detail || '2FA disable failed') }
  }

  async listVisionInspections(): Promise<any[]> {
    const res = await fetch('/api/v1/knowledge/vision-inspections', { headers: this.getHeaders() })
    if (!res.ok) return []
    return res.json()
  }

  async modelStatus(): Promise<any> {
    const res = await fetch('/api/v1/models/status', { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Model status failed')
    return res.json()
  }

  async unloadModel(model: string): Promise<any> {
    const res = await fetch('/api/v1/models/unload', {
      method: 'POST', headers: this.getHeaders(), body: JSON.stringify({ model }),
    })
    const data = await res.json().catch(() => ({ detail: 'Unload failed' }))
    if (!res.ok) throw new Error(data.detail || 'Unload failed')
    return data
  }

  async listUsers(): Promise<User[]> {
    const res = await fetch('/api/v1/auth/users', { headers: this.getHeaders() })
    if (!res.ok) throw new Error('Failed to list users (admin only)')
    return res.json()
  }

  async createUser(payload: { username: string; name: string; password: string; role: string; email?: string }): Promise<User> {
    const res = await fetch('/api/v1/auth/users', {
      method: 'POST', headers: this.getHeaders(), body: JSON.stringify(payload),
    })
    const data = await res.json().catch(() => ({ detail: 'Create user failed' }))
    if (!res.ok) throw new Error(data.detail || 'Create user failed')
    return data
  }

  async setUserActive(userId: string, isActive: boolean): Promise<User> {
    const res = await fetch(`/api/v1/auth/users/${userId}/active`, {
      method: 'PATCH', headers: this.getHeaders(), body: JSON.stringify({ is_active: isActive }),
    })
    const data = await res.json().catch(() => ({ detail: 'Update user failed' }))
    if (!res.ok) throw new Error(data.detail || 'Update user failed')
    return data
  }
}

export const api = new ApiClient()
