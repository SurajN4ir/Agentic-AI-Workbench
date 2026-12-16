# ADAMN control inventory · 2026-12-16

Static JSX sites grouped by module. Each header gives state, expected access and associated browser groups. A group exercises a subset of the module. Handler snippets identify local state transitions or callbacks. API lists are module dependencies. Dynamic instances, delegated controls and individual authorization checks require manual review.

## App

Session, agent, approval, authentication and export | account, role and session | chat, rename, export

Calls — api.downloadArtifact, /api/v1/tools, api.getToken, api.checkHealth, api.checkReady, api.getMe, api.setToken, api.listSessions, api.getSessionDetail, api.listArtifacts, api.deleteSession, api.renameSession, api.login, api.verify2fa, api.logout, api.uploadDocumentAsync, api.getIngestionJob, api.getKnowledgeDocument, api.profileDataset, api.streamAgentTask, api.generateArtifact, /api/v1/tools/sandbox, /api/v1/tools/math, api.createApproval

~~~text
746 button    type="button" onClick={() => { if (matched) { setSelectedCitation(matched) } else { setSelectedCitation({ citation_text: part, sou title="Click to inspect source chunk, dense/sparse similarity, and grounding evidence"
804 input   type="search" onChange={e => setFilter(e.target.value)} onKeyDown={e => { if (e.key === 'Escape') setFilter('') if (e.key === 'Enter') { const chat = conversations.find(c = placeholder="Find tools and recent chats" aria-label="Find tools and recent chats"
851 button   onClick={handleLogout} title="Logout"
882 form     onSubmit={handleLogin}
885 input    type="text" onChange={(e) => setUsername(e.target.value)}
899 input    type={showPassword ? 'text' : 'password'} onChange={(e) => setPassword(e.target.value)}
908 button   type="button" onClick={() => setShowPassword(!showPassword)} title={showPassword ? 'Hide password' : 'Show password'} aria-label={showPassword ? 'Hide password' : 'Show password'}
920 button   type="submit"
930 form     onSubmit={handleVerify2fa}
933 input    onChange={(e) => setTotpCode(e.target.value)} placeholder="123456"
942 button   type="submit"
946 button Cancel 2FA step type="button" onClick={() => { setTempToken(null); setLoginError(null) }}
955 button    onClick={handleNewChat} aria-label="New chat" title="New chat"
971 button   title={g.name} aria-label={g.keys.length===1?item.label:g.name} onClick={()=>setActiveTab(item.key)}
976 button  onClick={()=>{setActiveTab(item.key);setFilter('')}}
985 button    onClick={() => {handleSelectConversation(conversation); setFilter('')}} title={conversation.title}
995 summary ••• aria-label={'Manage '+conversation.title}
997 button Rename onClick={e=>{e.currentTarget.closest('details')?.removeAttribute('open');void editChat(conversation,false)}}
998 button Delete onClick={()=>void editChat(conversation,true)}
1013 button Switch type="button" onClick={handleLogout} aria-label="Switch profile"
1021 button  aria-label={item.label} onClick={()=>setActiveTab(item.key)}
1033 OperationsOverview  onNavigate={(tab) => setActiveTab(tab)} onLaunchPrompt={(workflowPrompt) => { setPrompt(workflowPrompt) setActiveTab('workbench') }} onOpenDeliverableModal={() => { setArtifactError(null) setShowArtifactForm(true) }}
1067 button   onClick={run}
1085 button Download onClick={() => void handleDownloadArtifact(artifact.filename)}
1118 button    onClick={() => setSelectedCitation(citation)}
1131 summary Why this answer / Evidence · tool call
1143 button Copy onClick={async e=>{ const button=e.currentTarget try {await navigator.clipboard.writeText(message.content);button.te
1148 button Save Markdown onClick={()=>{ const link=document.createElement('a') link.href=URL.createObjectURL(new Blob([message.content],{type
1155 button Edit prompt onClick={()=>setPrompt(currentConversation.messages[index-1].content)}
1166 button  Submit for Supervisor Approval type="button" onClick={() => { const lastAssistant = [...currentConversation.messages].reverse().find((m) => m.role === 'assistant
1193 button Download onClick={() => void handleDownloadArtifact(artifact.filename)}
1220 button × type="button" onClick={() => selectDataset(null)}
1224 input      type="file" onChange={(e) => void handleChatFileAttach(e)}
1230 textarea      onChange={(event) => setPrompt(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault() void handleExecuteAge placeholder="Message ADAMN..." aria-label="Message your local workbench"
1246 button  type="button" onClick={() => chatFileInputRef.current?.click()} title="Attach and index a document into Knowledge Hub" aria-label="Attach file"
1247 button  type="button" onClick={() => { setArtifactError(null) const lastMsg = [...currentConversation.messages].reverse().find((m) => m.ro title="Create a downloadable report or spreadsheet" aria-label="Create a file"
1254 select      onChange={(event) => setRoleOverride(event.target.value)} aria-label="Routing mode"
1262 button   onClick={() => agentRunning ? controllerRef.current?.abort() : void handleExecuteAgent()} aria-label={agentRunning ? 'Stop generation' : 'Send message'}
1274 KnowledgeHub  onClearTarget={() => setKnowledgeTarget(null)}
1276 TelemetryAnalyzer  onProfile={selectDataset} onSendToAI={(analysisPrompt) => { setPrompt(analysisPrompt) setActiveTab('workbench') }}
1290 summary Advanced &middot; Run Python in Docker
1292 textarea       onChange={(e) => setSandboxCode(e.target.value)} placeholder="Write Python code to execute in isolated Docker container..."
1301 button    onClick={handleRunSandboxCode}
1328 input    type="text" aria-label="Formula" placeholder="e.g. (79.4 - 57.2) / 57.2 * 100" onChange={(e) => setMathExpr(e.target.value)}
1339 button   type="button" onClick={() => setMathOperation(operation)}
1350 button Calculate onClick={handleRunMath}
1371 VisionStudio  onSendToWorkbench={(visionPrompt) => { setPrompt(visionPrompt) setActiveTab('workbench') }}
1379 AssetRegistry  onInvestigateAsset={(asset) => { setSelectedAssetForInvestigation(asset) setActiveTab('investigation') }} onRequestApproval={(asset) => { setApprovalSource({session: null, citations: []}) setApprovalActionType('schedule_ma
1399 IncidentInvestigation  onSubmitApproval={(target, action, evidence, session, citations) => { setApprovalSource({session, citations}) setApp onOpenWorkbench={(nextPrompt) => { setPrompt(nextPrompt) setActiveTab('workbench') }}
1438 CitationInspectorDrawer          onClose={() => setSelectedCitation(null)} onOpenInKnowledgeHub={(documentId, filename, chunkId) => { setKnowledgeTarget({ documentId, filename, chunkId }) set
1448 div   onMouseDown={(event) => { if (event.target === event.currentTarget && !artifactBusy) setShowArtifactForm(false) }}
1449 form          onSubmit={(event) => void handleGenerateArtifact(event)} aria-labelledby="artifact-form-title"
1452 button × type="button" onClick={() => setShowArtifactForm(false)} aria-label="Close"
1455 select   onChange={(event) => setArtifactFormat(event.target.value as typeof artifactFormat)}
1460 input Title  onChange={(event) => setArtifactTitle(event.target.value)}
1463 input  Include current chart from  type="checkbox" onChange={e=>setIncludeChart(e.target.checked)}
1468 textarea  onChange={(event) => setArtifactContent(event.target.value)} placeholder={artifactFormat === 'xlsx' ? 'Asset\tPressure\nNS-P101\t145.2 PSI' : 'Enter report content. Add verified
1473 button Cancel type="button" onClick={() => setShowArtifactForm(false)}
1474 button  Draft Prompt for AI type="button" onClick={() => { const aiPrompt = `Generate a ${artifactFormat.toUpperCase()} (.${artifactFormat}) deliverable title
1488 button  type="submit"
1494 div   onMouseDown={(event) => { if (event.target === event.currentTarget && !approvalBusy) setShowApprovalModal(false) }}
1495 form        onSubmit={async (event) => { event.preventDefault() setApprovalBusy(true) try { await api.createApproval({ session_i
1527 button × type="button" onClick={() => setShowApprovalModal(false)}
1531 select     onChange={(e) => setApprovalActionType(e.target.value as typeof approvalActionType)}
1539 input Target Equipment / Resource  onChange={(e) => setApprovalTarget(e.target.value)}
1543 input Proposed Operational Action  onChange={(e) => setApprovalAction(e.target.value)}
1547 textarea Grounded Evidence Summary  onChange={(e) => setApprovalEvidence(e.target.value)}
1550 button Cancel type="button" onClick={() => setShowApprovalModal(false)}
1552 button  type="submit"
~~~

## ApprovalsConsole

Approval requests and decisions | owner or reviewer | investigate

Calls — api.listApprovals, api.decideApproval

~~~text
101 button   onClick={() => setFilter(tab)}
113 button   onClick={() => void loadApprovals()} title="Refresh approvals"
211 input     type="text" onChange={(e) => setComments((prev) => ({ ...prev, [item.id]: e.target.value }))} placeholder="Supervisor review note (optional)..."
218 button   onClick={() => void handleDecision(item.id, 'approved')}
225 button Reject onClick={() => void handleDecision(item.id, 'rejected')}
~~~

## AssetRegistry

Assets and risk | authenticated, role checks | assets

Calls — api.seedDemoAssets, api.assetRisk, api.getToken, /api/v1/assets, /api/v1/assets/

~~~text
150 button   onClick={() => void handleSeed()}
153 button  Refresh onClick={() => void loadAssets()}
160 button  Register Asset onClick={() => setShowCreate(!showCreate)}
177 form     onSubmit={(e) => void handleCreate(e)}
182 input    onChange={(e) => setAssetCode(e.target.value)} placeholder="TG-8500"
186 input    onChange={(e) => setName(e.target.value)} placeholder="Steam Turbine Generator"
190 input    onChange={(e) => setAssetType(e.target.value)}
194 input    onChange={(e) => setLocation(e.target.value)}
198 input    type="number" onChange={(e) => setTempC(e.target.value)}
202 input    type="number" onChange={(e) => setVibMms(e.target.value)}
206 input    type="number" onChange={(e) => setPressurePsi(e.target.value)}
210 input    onChange={(e) => setLinkedDoc(e.target.value)} placeholder="turbine_manual.pdf"
214 button Cancel type="button" onClick={() => setShowCreate(false)}
215 button   type="submit"
295 button Investigate onClick={() => onInvestigateAsset(asset)}
301 button Work Order onClick={() => onRequestApproval(asset)}
307 button Predictive Risk onClick={() => void handleRisk(asset)}
314 button   onClick={() => void handleDelete(asset.id)} title="Delete asset"
~~~

## BenchmarkDashboard

Benchmark history and jobs | authenticated, privileged launch | Evaluations

Calls — api.getLatestBenchmark, api.getBenchmarkHistory, api.getBenchmarkProgress, api.triggerBenchmark, api.getBenchmarkRun

~~~text
226 select   onChange={(e) => handleSelectHistoricalRun(e.target.value)}
245 button   onClick={loadDashboardData} title="Refresh Evaluation Data"
254 button   onClick={() => setShowRunModal(true)} title={isAdmin ? 'Execute benchmark suite' : 'Admin role required to trigger benchmark execution'}
288 button   onClick={() => setError(null)}
482 button Reset category filter onClick={() => setActiveCategory('all')}
500 div      onClick={() => setActiveCategory(isSelected ? 'all' : catKey)}
562 button   onClick={() => setStatusFilter(st)}
580 input    type="text" onChange={(e) => setSearchQuery(e.target.value)} placeholder="Search scenarios or errors..."
617 tr           onClick={() => setInspectedCase(r)}
697 button   onClick={(e) => { e.stopPropagation() setInspectedCase(r) }} title="Inspect Scenario Trace"
749 button   onClick={() => setInspectedCase(null)}
830 button Close Trace onClick={() => setInspectedCase(null)}
850 button   onClick={() => setShowRunModal(false)}
868 select         onChange={(e) => setRunCategoryFilter(e.target.value)}
891 input    type="checkbox" onChange={(e) => setRunMockMode(e.target.checked)}
906 button Cancel onClick={() => setShowRunModal(false)}
912 button Initiate Run onClick={handleStartRun}
~~~

## CitationInspectorDrawer

Citation state and chunk navigation | document access | chat, pdf_grounding

Calls — 

~~~text
100 button   onClick={onClose} title="Close Inspector"
135 button  View in Knowledge Hub type="button" onClick={() => onOpenInKnowledgeHub(citation.document_id, citation.source_file, citation.chunk_id)}
287 button  Inspect in Hub type="button" onClick={() => onOpenInKnowledgeHub(citation.document_id, citation.source_file, citation.chunk_id)} title="Open this exact chunk in the Knowledge Hub inspector"
298 button   type="button" onClick={handleCopyChunk}
337 button    type="button" onClick={() => onOpenInKnowledgeHub(citation.document_id, citation.source_file, citation.chunk_id)} title="Inspect document chunks in Knowledge Hub"
355 button    type="button" onClick={() => onOpenInKnowledgeHub(citation.document_id, citation.source_file, citation.chunk_id)} title="Inspect single chunk details in Knowledge Hub"
~~~

## DatasetChart

Browser dataset preview | current dataset | telemetry, partial

Calls — 

~~~text
83 button Export chart report onClick={report}
86 button  onClick={()=>update({kind:k})}
88 select    aria-label="Chart metric" onChange={e=>update({metric:e.target.value})}
92 select   aria-label="Window size" onChange={e=>update({size:Number(e.target.value),start:0})}
100 svg        aria-label={kind+' chart of '+profile.filename} onMouseLeave={()=>setHover(null)}
111 g    onMouseEnter={()=>setHover(i)}
136 rect    onMouseEnter={()=>setHover(i)} onClick={()=>setHover(i)}
146 input First row  aria-label="First row" type="range" onChange={e=>update({start:Number(e.target.value)})}
147 input Peak line % aria-label="Peak line" type="range" onChange={e=>update({threshold:Number(e.target.value)})}
148 button Reset view onClick={()=>update(initialView)}
~~~

## Deliverables

Session files | owner, admin direct read override | library

Calls — api.myDeliverables, api.downloadArtifact

~~~text
45 input    aria-label="Filter files" placeholder="Search your generated files" onChange={e=>setSearch(e.target.value)}
46 button Refresh onClick={()=>setRefresh(r=>r+1)}
50 button Close preview onClick={()=>setPreview(null)}
55 button Open chat onClick={()=>open(file.session_id)}
56 button Preview onClick={()=>read(file,true)}
57 button Download onClick={()=>read(file)}
~~~

## GovernanceConsole

Accounts, workspaces and MFA | self or administrator | Governance

Calls — api.listWorkspaces, api.totpSetup, api.totpEnable, api.totpDisable, api.createWorkspace, api.addWorkspaceMember, api.dashboardSummary, api.listUsers, api.createUser, api.setUserActive

~~~text
81 button Refresh posture onClick={() => void load()}
101 form     onSubmit={(e) => void createUser(e)}
104 input   type={k === 'password' ? 'password' : 'text'} onChange={(e) => setForm({ ...form, [k]: e.target.value })}
108 select   onChange={(e) => setForm({ ...form, role: e.target.value })}
112 button
121 button  onClick={() => void toggle(u)}
138 button Start 2FA enrollment onClick={() => void startTotpSetup()}
139 input     onChange={(e) => setTotpCode(e.target.value)} placeholder="6-digit code"
142 button Confirm &amp; enable onClick={() => void enableTotp()}
143 button Disable 2FA onClick={() => void disableTotp()}
159 form    onSubmit={(e) => void createWorkspace(e)}
160 input    onChange={(e) => setWsName(e.target.value)} placeholder="New workspace name"
161 button Create workspace
171 form     onSubmit={(e) => void addMember(e)}
173 select    onChange={(e) => setMemberWsId(e.target.value)}
179 input User ID to add (owner only)  onChange={(e) => setMemberUserId(e.target.value)} placeholder="user UUID"
181 button Add member
~~~

## IncidentInvestigation

Investigations, evidence and files | authenticated | investigate

Calls — api.listInvestigations, api.exportInvestigationMd, api.exportInvestigation, api.getToken, /api/v1/assets, /api/v1/knowledge/search, /api/v1/agent/run, api.createInvestigation

~~~text
253 input     onChange={(e) => setAssetCode(e.target.value)}
268 input    onChange={(e) => setSymptom(e.target.value)}
277 button    onClick={() => void runInvestigation()}
319 button  Export .md onClick={() => void exportReport(savedId)}
323 button  Export .docx onClick={() => void exportReport(savedId, 'docx')}
327 button  Export .pdf onClick={() => void exportReport(savedId, 'pdf')}
333 button  Submit for HITL Approval onClick={() => onSubmitApproval( result.assetCode, `Incident corrective action for ${result.assetCode}`, result.anal
347 button Continue in Chat Workbench onClick={() => onOpenWorkbench(`Follow up on ${result.assetCode} investigation: ${result.symptom}`)}
405 button .md onClick={() => void exportReport(h.id, 'md')}
406 button .docx onClick={() => void exportReport(h.id, 'docx')}
407 button .pdf onClick={() => void exportReport(h.id, 'pdf')}
~~~

## IntegrationConsole

Integration health and evaluation jobs | administrator | Security and integrations

Calls — api.getToken, /api/v1/integrations/status, /api/v1/security-lab/runs, /api/v1/security-lab/runs/

~~~text
161 button  Refresh status onClick={() => void refresh().catch((err) => setError(String(err)))}
215 select   onChange={(event) => setSelectedModel(event.target.value)}
224 input    type="checkbox" onChange={() => toggleProbe(probe)}
231 input Wall-clock limit: s  type="range" onChange={(event) => setTimeoutSeconds(Number(event.target.value))}
235 button   onClick={() => void startRun()}
258 button  onClick={() => void downloadReport(run.run_id, filename)}
~~~

## KnowledgeHub

Collections, jobs, documents, chunks | owner or administrator | chat, pdf_grounding

Calls — api.listCollections, api.listKnowledgeDocuments, api.getReindexStatus, api.uploadDocument, api.createCollection, api.deleteCollection, api.deleteDocument, api.reassignDocument, api.triggerReindex, api.listDocumentChunks, api.getChunkDetail, api.searchKnowledgeWithBreakdown

~~~text
400 button  New collection onClick={() => setShowCreateCollModal(true)}
407 button  Upload document onClick={() => setShowUploadModal(true)}
414 button   onClick={loadData} title="Refresh Knowledge Hub"
459 button  Documents ( ) onClick={() => setActiveView('documents')}
470 button  Collections ( ) onClick={() => setActiveView('collections')}
481 button  Search evidence onClick={() => setActiveView('retrieval')}
501 button   onClick={() => setError(null)}
512 button   onClick={() => setActionSuccess(null)}
531 select    onChange={(e) => setSelectedCollection(e.target.value)}
548 select         onChange={(e) => setSelectedFileType(e.target.value)}
568 input    type="text" onChange={(e) => setDocSearchQuery(e.target.value)} placeholder="Filter by filename or hash..."
577 button Reset onClick={() => { setDocSearchQuery('') setSelectedCollection('all') setSelectedFileType('all') }}
614 button Choose a file onClick={() => setShowUploadModal(true)}
686 button  Chunks onClick={() => setInspectingDoc(doc)} title="Inspect document vector chunks"
696 button  Re-index onClick={() => handleTriggerReindex(doc)} title="Re-extract and re-embed document chunks"
707 button   onClick={() => { setDocToReassign(doc) setReassignCollTarget(doc.collection_id) }} title="Reassign to another collection"
719 button   onClick={() => handleDeleteDocument(doc)} title="Delete document"
750 button  Create Collection onClick={() => setShowCreateCollModal(true)}
807 button View Documents  onClick={() => { setSelectedCollection(coll.name) setActiveView('documents') }}
818 button   onClick={() => { setCollToDelete(coll) setDeleteMode('reassign') setReassignTarget('default') }} title="Delete collection"
855 form         onSubmit={handleRunSearch}
859 textarea    onChange={(e) => setSearchQuery(e.target.value)} placeholder="e.g. maximum turbine bearing temperature limit under full load"
873 select    onChange={(e) => setSearchCollection(e.target.value)}
894 input    type="range" onChange={(e) => setSearchTopK(Number(e.target.value))}
908 input    type="range" onChange={(e) => setSearchMinSim(Number(e.target.value))}
920 button    type="submit"
939 button    onClick={handleCopyContext}
1035 button Inspect Raw Metadata onClick={() => handleViewChunkDetail(item.chunk_id)}
1070 button   aria-label="Close chunk inspector" onClick={() => setInspectingDoc(null)}
1083 select        onChange={(e) => setChunkSectionFilter(e.target.value)}
1099 input    type="text" onChange={(e) => setChunkSearchQuery(e.target.value)} placeholder="Filter chunk text..."
1139 button Raw View onClick={() => handleViewChunkDetail(chunk.id)}
1173 button   onClick={() => loadChunks(inspectingDoc.id, chunkPage - 1)}
1180 button   onClick={() => loadChunks(inspectingDoc.id, chunkPage + 1)}
1216 button   onClick={() => setSelectedChunkDetail(null)}
1248 button Close onClick={() => setSelectedChunkDetail(null)}
1270 button   onClick={() => setShowUploadModal(false)}
1278 form     onSubmit={handleUpload}
1281 select   onChange={(e) => setTargetCollection(e.target.value)}
1296 input     type="file" onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
1308 button Cancel type="button" onClick={() => setShowUploadModal(false)}
1315 button   type="submit"
1345 button   onClick={() => setShowCreateCollModal(false)}
1353 form     onSubmit={handleCreateCollection}
1358 input    type="text" onChange={(e) => setNewCollName(e.target.value)} placeholder="e.g. aero-turbines-2026"
1370 input    type="text" onChange={(e) => setNewCollDesc(e.target.value)} placeholder="e.g. Maintenance specifications and thermal barrier test data"
1380 button Cancel type="button" onClick={() => setShowCreateCollModal(false)}
1387 button   type="submit"
1411 button   onClick={() => setCollToDelete(null)}
1427 input    type="radio" onChange={() => setDeleteMode('reassign')}
1439 select   onChange={(e) => setReassignTarget(e.target.value)}
1456 input    type="radio" onChange={() => setDeleteMode('cascade')}
1469 button Cancel onClick={() => setCollToDelete(null)}
1475 button   onClick={handleDeleteCollection}
1499 button   onClick={() => setDocToReassign(null)}
1504 form     onSubmit={handleReassignDocument}
1514 select   onChange={(e) => setReassignCollTarget(e.target.value)}
1528 button Cancel type="button" onClick={() => setDocToReassign(null)}
1535 button   type="submit"
~~~

## ModelManager

Local models and assignments | administrator | Model Manager

Calls — api.modelStatus, api.unloadModel, api.getToken, /api/v1/agent/models, /api/v1/routing/models/assign

~~~text
103 button  Refresh Ollama Models onClick={() => void loadModels()}
131 button  onClick={() => void handleUnload(m.name)}
180 select    onChange={(e) => void handleAssign(role, e.target.value)}
~~~

## ObservabilityConsole

Health and audit | admin audit access | Observability

Calls — api.getToken, /api/v1/models/lifecycle, /api/v1/audit/events

~~~text
111 button  Refresh Telemetry onClick={() => void refresh()}
230 input    type="text" onChange={(e) => setSearchQuery(e.target.value)} placeholder="Filter events..."
238 select    onChange={(e) => setEventFilter(e.target.value)}
~~~

## OperationsOverview

Dashboard summary and activity | authenticated | Operations Center

Calls — api.dashboardSummary, api.getToken, /api/v1/agent/models, /api/v1/audit/events, api.listKnowledgeDocuments, api.listCollections, api.getLatestBenchmark

~~~text
149 button  Open Chat Workbench onClick={() => onNavigate('workbench')}
156 button  Upload Dataset / Docs onClick={() => onNavigate('knowledge')}
259 button    onClick={() => onNavigate('workbench')}
277 button    onClick={() => onNavigate('knowledge')}
295 button    onClick={() => onNavigate('sandbox')}
313 button    onClick={() => { onNavigate('workbench') onOpenDeliverableModal() }}
424 button Open Knowledge Hub onClick={() => onNavigate('knowledge')}
430 button View Evaluations onClick={() => onNavigate('benchmarks')}
441 button Upload Document onClick={() => onNavigate('knowledge')}
464 button Query AI onClick={() => onLaunchPrompt(`Summarize the key findings and thresholds in '${doc.filename}' with citations.`) }
~~~

## PipelineInspector

Route decision | authenticated | route

Calls — api.getToken, /api/v1/routing/route

~~~text
106 input    onChange={(e) => setTestPrompt(e.target.value)} placeholder="Enter any prompt to test how TaskRouter classifies it..."
112 button    onClick={() => void handleTestRoute()}
~~~

## TelemetryAnalyzer

Dataset profiling and ingestion | authenticated | telemetry

Calls — api.profileDataset, api.uploadDocument

~~~text
89 input     type="file" onChange={(e) => void handleFilePick(e)}
96 button  Upload CSV or XLSX onClick={() => fileInputRef.current?.click()}
104 button  Analyze with Local AI  onClick={handleAnalyzeWithAI}
167 button Select dataset onClick={() => fileInputRef.current?.click()}
~~~

## VisionStudio

Vision inspections | authenticated | vision

Calls — api.listVisionInspections, api.getToken, /api/v1/knowledge/vision-inspect, api.verifyVisionInspection

~~~text
83 input     type="file" onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
90 button  Select Equipment Image onClick={() => fileInputRef.current?.click()}
116 button  Click to upload PNG, JPG, WEBP, or TIFF onClick={() => fileInputRef.current?.click()}
127 textarea    onChange={(e) => setPrompt(e.target.value)}
134 button    onClick={() => void handleInspect()}
199 button Cross-Check Findings in AI Chat Workbench onClick={() => onSendToWorkbench( `Analyze these inspection findings from '${result.filename}' against Knowledge Hub
219 button   onClick={() => void (async () => { try { await api.verifyVisionInspection(h.inspection_id, !h.verified_by_human); aw
~~~
