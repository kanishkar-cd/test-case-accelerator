import { useEffect, useState, type CSSProperties, type ReactNode } from 'react'
import { ArrowRight, BarChart3, Bot, BrainCircuit, CheckCircle2, ChevronDown, ChevronUp, CircleAlert, Clipboard, Clock3, Code2, Download, Eye, FileArchive, FolderGit2, FolderKanban, Gauge, GitBranch, History as HistoryIcon, Layers3, Lightbulb, RefreshCw, Search, ShieldCheck, Sparkles, Target, TestTube2, Trash2, TrendingUp, Upload, X } from 'lucide-react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { api, securityScanErrorMessage } from '../api/client'
import type { TestCase } from '../api/types'
import { Badge, Button, Empty, ErrorNotice, Loading, MetricCard, PageHeader, Section } from '../components/ui'
import { useAppState } from '../state/app-state'

const tone = (status?: string) => status === 'Verified' || status === 'READY' || status === 'complete' ? 'success' : status === 'Failed' || status === 'FAILED' || status === 'failed' ? 'danger' : status === 'Partial' || status === 'PROCESSING' ? 'warning' : 'info'

function testGroup(test: TestCase) {
  const traceability = test.traceability
  for (const key of ['module', 'feature', 'component']) {
    const value = traceability?.[key]
    if (typeof value === 'string' && value.trim()) return value
  }
  return test.category
}

function confidenceLabel(value?: number) {
  if (value == null) return { label: 'Pending review', tone: 'neutral' as const, level: 0 }
  if (value >= 0.85) return { label: 'Strong confidence', tone: 'success' as const, level: 3 }
  if (value >= 0.65) return { label: 'Good confidence', tone: 'info' as const, level: 2 }
  return { label: 'Needs review', tone: 'warning' as const, level: 1 }
}

function ResultSkeleton() {
  return <div className="skeleton-grid" aria-label="Loading saved results">{[0, 1, 2].map((item) => <div className="skeleton-card" key={item}><i /><span /><span /></div>)}</div>
}

function download(name: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${name}.json`
  anchor.click()
  URL.revokeObjectURL(url)
}

function stage3ItemLabel(group: string, item: object, index: number) {
  const value = item as Record<string, unknown>
  if (group === 'Endpoints') return `${String(value.method ?? '')} ${String(value.route ?? '')}`.trim()
  if (group === 'Request Models') return String(value.request_model ?? value.request_type ?? `Request ${index + 1}`)
  if (group === 'Response Models') return String(value.response_model ?? value.response_type ?? `Response ${index + 1}`)
  if (group === 'Exceptions') {
    const exceptions = value.exceptions
    return Array.isArray(exceptions) ? exceptions.join(', ') : `Exception ${index + 1}`
  }
  if (group === 'Semgrep Findings') return String(value.rule_id ?? value.message ?? `Finding ${index + 1}`)
  return String(value.qualified_name ?? value.name ?? value.module ?? value.path ?? value.symbol ?? `Item ${index + 1}`)
}

function ActiveProjectGate({ children }: { children: ReactNode }) {
  const state = useAppState()
  const navigate = useNavigate()
  return state.activeProjectId ? <>{children}</> : <Empty title="Choose a project" detail="Select a project to view its saved results." action={<Button onClick={() => navigate('/projects')}>View projects</Button>} />
}

function RegenerateStage4Action({ projectId }: { projectId: string }) {
  const state = useAppState()
  const [confirming, setConfirming] = useState(false)
  const [regenerating, setRegenerating] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  const regenerate = async () => {
    setRegenerating(true)
    setError('')
    try {
      await api.regenerateFromStage4(projectId)
      await Promise.all([state.refreshProjects(), state.refreshProjectArtifacts(projectId)])
      setConfirming(false)
      setSuccess(true)
      window.setTimeout(() => setSuccess(false), 4000)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Pipeline regeneration failed.')
    } finally {
      setRegenerating(false)
    }
  }

  return <>
    <Button variant="secondary" onClick={() => { setError(''); setConfirming(true) }} disabled={regenerating}>
      <RefreshCw className={regenerating ? 'spin' : ''} size={16} /> {regenerating ? 'Regenerating pipeline...' : 'Regenerate from Stage 4'}
    </Button>
    {confirming && <div className="dialog-backdrop" role="presentation"><div className="confirm-dialog regeneration-dialog" role="alertdialog" aria-modal="true" aria-labelledby="regenerate-title">
      <button className="dialog-close" aria-label="Close" onClick={() => setConfirming(false)} disabled={regenerating}><X size={18} /></button>
      <span className="dialog-regenerate"><RefreshCw size={21} /></span>
      <h2 id="regenerate-title">Regenerate from Stage 4</h2>
      <p>This will preserve Code Understanding and regenerate:</p>
      <ul><li>Test Generation</li><li>Test Verification</li><li>Quality Evaluation</li><li>Quality Optimization</li><li>Runtime Execution Plan</li></ul>
      {error && <ErrorNotice message={error} />}
      <div className="dialog-actions"><Button variant="secondary" onClick={() => setConfirming(false)} disabled={regenerating}>Cancel</Button><Button onClick={() => void regenerate()} disabled={regenerating}>{regenerating ? <><RefreshCw className="spin" size={16} /> Regenerating pipeline...</> : 'Regenerate from Stage 4'}</Button></div>
    </div></div>}
    {success && <div className="toast toast-success" role="status"><CheckCircle2 size={18} /> Pipeline regenerated successfully from Stage 4.</div>}
  </>
}

export function Dashboard() {
  const state = useAppState()
  const navigate = useNavigate()
  return <div className="landing-page">
    <div className="landing-content">
      <div className="eyebrow"><ShieldCheck size={16} /> AI-assisted test design</div>
      <h1>Turn your codebase into a verified test suite.</h1>
      <p>Choose a source. TestForge handles analysis, generation, verification, and quality optimization automatically.</p>
      <div className="landing-actions">
        <button className="source-action" onClick={() => state.openUpload('zip')}><span><Upload size={24} /></span><div><strong>Upload ZIP</strong><small>Add a source archive from your computer</small></div><ArrowRight size={20} /></button>
        <button className="source-action" onClick={() => state.openUpload('github')}><span><GitBranch size={24} /></span><div><strong>Import from GitHub</strong><small>Analyze a public repository</small></div><ArrowRight size={20} /></button>
      </div>
      <div className="landing-assurance"><CheckCircle2 size={16} /><span>Automatic verification</span><CheckCircle2 size={16} /><span>Quality-driven regeneration</span><CheckCircle2 size={16} /><span>Saved results</span></div>
      {state.projects.length > 0 && <div className="recent-projects"><div className="recent-heading"><span>Recent projects</span><small>Select a project to reopen its saved workspace</small></div><div className="recent-project-grid">{state.projects.slice(0, 3).map((project) => <button key={project.id} onClick={() => { state.setActiveProjectId(project.id); navigate(`/security-report/${project.id}`) }}><span className="recent-project-icon">{project.source_type === 'GITHUB' ? <GitBranch size={18} /> : <FileArchive size={18} />}</span><div><strong>{project.name}</strong><small>{new Date(project.updated_at).toLocaleDateString()}</small></div><Badge tone={tone(project.status)}>{project.status}</Badge></button>)}</div></div>}
    </div>
  </div>
}

export function Projects() {
  const state = useAppState()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [pendingDelete, setPendingDelete] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const filtered = state.projects.filter((project) => project.name.toLowerCase().includes(query.toLowerCase()))
  const selectProject = (id: string) => { state.setActiveProjectId(id); navigate(`/security-report/${id}`) }
  const projectToDelete = state.projects.find((project) => project.id === pendingDelete)
  const confirmDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true); setDeleteError('')
    try {
      await api.deleteProject(pendingDelete)
      state.removeProject(pendingDelete)
      setPendingDelete(null)
      await state.refreshProjects()
    } catch (reason) {
      setDeleteError(reason instanceof Error ? reason.message : 'The project could not be deleted.')
    } finally { setDeleting(false) }
  }
  return <div className="page"><PageHeader title="Projects" subtitle="Browse previous projects and reopen their saved test results." action={<div className="header-actions"><Button variant="secondary" onClick={() => state.openUpload('github')}><GitBranch size={16} /> Import GitHub</Button><Button onClick={() => state.openUpload('zip')}><Upload size={16} /> Upload ZIP</Button></div>} />
    <div className="project-toolbar"><div className="search-field"><Search size={17} /><input aria-label="Search projects" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search projects" /></div><span>{filtered.length} project{filtered.length === 1 ? '' : 's'}</span></div>
    {filtered.length ? <div className="project-card-grid">{filtered.map((project) => <article className="project-card" key={project.id}><button className="project-card-open" onClick={() => selectProject(project.id)}><div className="project-card-head"><span>{project.source_type === 'GITHUB' ? <GitBranch size={20} /> : <FileArchive size={20} />}</span><Badge tone={tone(project.status)}>{project.status}</Badge></div><h2>{project.name}</h2><p>{project.description || 'No project description provided.'}</p><div className="project-card-meta"><span>{project.source_type === 'GITHUB' ? 'GitHub repository' : 'ZIP archive'}</span><time>{new Date(project.updated_at).toLocaleDateString()}</time></div><div className="project-card-link">Open workspace <ArrowRight size={16} /></div></button><button className="project-delete" aria-label={`Delete ${project.name}`} onClick={() => { setPendingDelete(project.id); setDeleteError('') }}><Trash2 size={16} /> Delete</button></article>)}</div> : <Empty title="No projects found" detail={query ? 'Try a different search.' : 'Upload a ZIP or import a GitHub repository to get started.'} />}
    {projectToDelete && <div className="dialog-backdrop" role="presentation"><div className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="delete-title"><button className="dialog-close" aria-label="Close" onClick={() => setPendingDelete(null)}><X size={18} /></button><span className="dialog-danger"><Trash2 size={21} /></span><h2 id="delete-title">Delete {projectToDelete.name}?</h2><p>This permanently removes the project and its saved analysis. This action cannot be undone.</p>{deleteError && <ErrorNotice message={deleteError} />}<div className="dialog-actions"><Button variant="secondary" onClick={() => setPendingDelete(null)} disabled={deleting}>Cancel</Button><Button onClick={confirmDelete} disabled={deleting}>{deleting ? 'Deleting…' : 'Delete project'}</Button></div></div></div>}
  </div>
}

export function ProjectRedirect() {
  const { id = '' } = useParams()
  const state = useAppState()
  useEffect(() => { if (id) state.setActiveProjectId(id) }, [id])
  return <Navigate to={`/security-report/${id}`} replace />
}

export function ProcessingPage() {
  const { id = '' } = useParams()
  const state = useAppState()
  const navigate = useNavigate()
  const job = state.jobs[id]
  const [stage3Open, setStage3Open] = useState(true)
  const [jsonOpen, setJsonOpen] = useState(false)
  const [copied, setCopied] = useState(false)
  const understanding = state.artifacts.understanding
  const stage3 = understanding?.result
  const developerMode = state.developerMode(id)
  const stage3Groups = stage3 ? [
    ['Modules', stage3.modules ?? []],
    ['Imports', stage3.imports ?? []],
    ['Functions', stage3.functions ?? []],
    ['Classes', stage3.classes ?? []],
    ['Endpoints', stage3.api_endpoints ?? []],
    ['Request Models', (stage3.api_endpoints ?? []).filter((item) => item.request_model ?? item.request_type)],
    ['Response Models', (stage3.api_endpoints ?? []).filter((item) => item.response_model ?? item.response_type)],
    ['SQLAlchemy Models', (stage3.classes ?? stage3.data_models ?? []).filter((item) => Array.isArray(item.sqlalchemy_model_usage) && item.sqlalchemy_model_usage.length > 0)],
    ['Exceptions', (stage3.functions ?? []).filter((item) => Array.isArray(item.exceptions) && item.exceptions.length > 0)],
    ['Test Targets', stage3.test_targets ?? []],
    ['Semgrep Findings', stage3.security_findings ?? []],
  ] as const : []
  const rawStage3Json = understanding ? JSON.stringify(understanding, null, 2) : ''
  const copyStage3 = async () => {
    if (!understanding) return
    await navigator.clipboard.writeText(rawStage3Json)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }
  useEffect(() => { if (id && state.activeProjectId !== id) state.setActiveProjectId(id) }, [id])
  useEffect(() => { if (job?.status === 'complete') { const timer = window.setTimeout(() => navigate(job.completionPath, { replace: true }), 700); return () => window.clearTimeout(timer) } }, [job?.status, job?.completionPath, navigate])
  if (!job) return <div className="page narrow"><PageHeader title="Loading saved results" subtitle="Checking the latest analysis for this project." /><Loading /></div>
  return <div className="assistant-page"><div className="assistant-workspace">
    {job.kind === 'pipeline' && <label className="developer-mode-toggle"><span><strong>Developer Mode</strong><small>Pause after Stage 3 for validation</small></span><input type="checkbox" checked={developerMode} onChange={(event) => state.setDeveloperMode(id, event.target.checked)} /></label>}
    <header className="assistant-header"><div className={`assistant-avatar ${job.status}`}><Bot size={26} /></div><div><span className="assistant-presence"><i /> TestForge AI · {job.status === 'running' ? 'Working' : job.status === 'complete' ? 'Complete' : 'Paused'}</span><h1>{job.projectName}</h1></div><Badge tone={job.status === 'failed' ? 'danger' : job.status === 'complete' ? 'success' : 'info'}>{job.status}</Badge></header>
    <section className="assistant-message"><div className="message-icon"><Sparkles size={18} /></div><div><span>Current task</span><h2>{job.status === 'failed' ? 'I need your attention' : job.status === 'complete' ? (job.kind === 'security_scan' ? 'Your security report is ready' : 'Your verified test suite is ready') : job.stage}</h2><p>{job.status === 'running' ? (job.kind === 'security_scan' ? 'Semgrep is checking the uploaded source for security findings. Test generation has not started.' : 'I’m reading your project, checking assumptions against source evidence, and improving weak coverage automatically. No action is needed.') : job.status === 'complete' ? (job.kind === 'security_scan' ? 'The scan is saved. Opening the Security Report for your review.' : 'I’ve saved the optimized test suite and quality report. Opening your workspace now.') : 'Everything completed so far is saved. You can return to the project at any time.'}</p></div></section>
    {job.status === 'failed' && job.error && <ErrorNotice message={job.error} />}
    <div className="assistant-stats"><div><Gauge size={18} /><span>Progress<strong>{job.progress}%</strong></span></div><div><Clock3 size={18} /><span>Estimated time<strong>{job.estimatedTime}</strong></span></div><div><TrendingUp size={18} /><span>{job.retryAttempt ? 'Retry attempt' : 'Quality iteration'}<strong>{job.retryAttempt || job.iteration || 'Preparing'}</strong></span></div></div>
    {job.resumedStage && <p className="muted">Resumed stage: {job.resumedStage.replaceAll('_', ' ')}</p>}
    <div className="progress-track assistant-progress" aria-label={`${job.progress}% complete`}><i style={{ width: `${job.progress}%` }} /></div>
    {understanding && stage3 && <section className="stage3-analysis">
      <button className="stage3-analysis-head" aria-expanded={stage3Open} onClick={() => setStage3Open((open) => !open)}><span><Code2 size={18} /><strong>Stage 3 Analysis</strong></span>{stage3Open ? <ChevronUp size={18} /> : <ChevronDown size={18} />}</button>
      {stage3Open && <div className="stage3-analysis-body">
        <div className="stage3-analysis-grid">{stage3Groups.map(([label, items]) => <div key={label}><span>{label}</span><strong>{items.length}</strong>{items.length > 0 && <small>{items.slice(0, 8).map((item, index) => stage3ItemLabel(label, item, index)).join(' · ')}{items.length > 8 ? ` · +${items.length - 8} more` : ''}</small>}</div>)}</div>
        <div className="stage3-actions"><Button variant="secondary" onClick={() => setJsonOpen((open) => !open)}><Eye size={15} /> View JSON</Button><Button variant="secondary" onClick={() => void copyStage3()}><Clipboard size={15} /> {copied ? 'Copied' : 'Copy JSON'}</Button><Button variant="secondary" onClick={() => download(`${job.projectName}-stage-3-response`, understanding)}><Download size={15} /> Download JSON</Button>{job.pausedAfterStage3 && <Button onClick={() => { const project = state.projects.find((item) => item.id === id); if (project) state.continuePipeline(project) }}><ArrowRight size={15} /> Continue Pipeline</Button>}</div>
        {jsonOpen && <pre className="stage3-json">{rawStage3Json}</pre>}
      </div>}
    </section>}
    <section className="activity-timeline"><div className="timeline-heading"><div><h2>AI activity</h2><p>Live milestones from this analysis</p></div>{job.status === 'running' && <span className="thinking"><i /><i /><i /></span>}</div>
      <div className="timeline-list">{[...job.timeline].reverse().map((activity, index) => <article key={activity.id} className={activity.status}><span className="timeline-marker">{activity.status === 'failed' ? <CircleAlert size={16} /> : activity.status === 'active' ? <Sparkles size={16} /> : <CheckCircle2 size={16} />}</span><div><strong>{activity.label}</strong><p>{activity.detail}</p></div><time>{index === 0 && job.status === 'running' ? 'Just now' : activity.at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time></article>)}</div>
    </section>
    {job.status === 'failed' && (
      <div style={{ display: 'flex', gap: '12px', marginTop: '16px' }}>
        <Button
          disabled={job.stage.startsWith('Resuming')}
          onClick={() => {
            const project = state.projects.find((p) => p.id === id)
            if (project) {
              if (job.kind === 'security_scan') state.retrySecurityScan(project)
              else state.resumePipeline(project)
            }
          }}
        >
          {job.stage.startsWith('Resuming') ? 'Resuming...' : 'Retry'}
        </Button>
        <Button
          variant="secondary"
          disabled={job.stage.startsWith('Resuming')}
          onClick={() => {
            const project = state.projects.find((p) => p.id === id)
            if (project) {
              if (job.kind === 'security_scan') state.startSecurityScan(project)
              else state.startPipeline(project)
            }
          }}
        >
          Restart
        </Button>
        <Button variant="secondary" disabled={job.stage.startsWith('Resuming')} onClick={() => navigate('/projects')}>
          Back to projects
        </Button>
      </div>
    )}
  </div></div>
}

const severityTone = (severity: string) => severity === 'ERROR' || severity === 'CRITICAL' || severity === 'HIGH'
  ? 'danger' as const
  : severity === 'WARNING' || severity === 'MEDIUM'
    ? 'warning' as const
    : 'info' as const

function formatScanDuration(duration?: number | null) {
  if (duration == null) return '—'
  if (duration < 1000) return `${duration} ms`
  return `${(duration / 1000).toFixed(duration < 10_000 ? 1 : 0)} s`
}

export function SecurityReportPage() {
  const { id = '' } = useParams()
  const state = useAppState()
  const navigate = useNavigate()
  useEffect(() => { if (id && state.activeProjectId !== id) state.setActiveProjectId(id) }, [id])
  const project = state.projects.find((item) => item.id === id)
  const scan = state.artifacts.securityScan
  const summary = scan?.summary
  const severities = Object.entries(summary?.by_severity ?? {}).sort(([, left], [, right]) => right - left)
  const proceed = () => {
    if (!project || scan?.status !== 'completed') return
    state.startPipeline(project)
    navigate(`/processing/${project.id}`)
  }
  useEffect(() => {
    if (!id || state.activeProjectId !== id) return
    void api.latestSecurityScan(id)
      .then((latest) => state.setArtifacts((current) => ({ ...current, securityScan: latest })))
      .catch(() => undefined)
  }, [id, state.activeProjectId])

  if (state.activeProjectId !== id) return <div className="page"><PageHeader title="Security Report" subtitle="Loading the selected project." /><Loading /></div>
  if (state.artifactsLoading && !scan) return <div className="page"><PageHeader title="Security Report" subtitle="Loading the latest Semgrep scan." /><Loading /></div>
  if (!scan) return <div className="page"><PageHeader title="Security Report" subtitle="Review security findings before test generation." /><Empty title="No security scan found" detail="Run a security scan for this project before continuing." action={<Button onClick={() => navigate('/projects')}>Back to projects</Button>} /></div>

  return <div className="page">
    <PageHeader
      title="Security Report"
      subtitle={project ? `Semgrep findings for ${project.name}.` : 'Semgrep scan results.'}
      action={<div className="header-actions"><Button variant="secondary" onClick={() => download(`${project?.name ?? 'project'}-security-scan`, scan)}><Download size={16} /> Download JSON</Button>{scan.status === 'failed' && project && <Button variant="secondary" onClick={() => { state.retrySecurityScan(project); navigate(`/processing/${project.id}`) }}>Retry Security Scan</Button>}<Button disabled={scan.status !== 'completed'} onClick={proceed}>Proceed to Test Case Generation <ArrowRight size={16} /></Button></div>}
    />
    <div className="metrics">
      <MetricCard icon={ShieldCheck} title="Scan status" value={<Badge tone={tone(scan.status)}>{scan.status}</Badge>} helper={`Progress ${scan.progress_percent}%`} />
      <MetricCard icon={Clock3} title="Duration" value={formatScanDuration(summary?.duration_ms)} helper="Semgrep execution time" />
      <MetricCard icon={FileArchive} title="Files scanned" value={summary?.files_scanned ?? 0} helper={`${summary?.errors ?? 0} scanner errors`} />
      <MetricCard icon={CircleAlert} title="Findings" value={summary?.total_findings ?? scan.findings.length} helper="Total detected issues" />
    </div>
    {scan.error_message && <ErrorNotice message={securityScanErrorMessage(scan.error_message)} />}
    <Section title="Scanner diagnostics" description="Parser issues, unsupported targets, warnings, and genuine scanner failures reported by Semgrep.">
      <div className="security-severity-grid"><div><span>Scanner failures</span><strong>{summary?.errors ?? 0}</strong></div><div><span>Parser issues</span><strong>{summary?.parser_errors ?? 0}</strong></div><div><span>Warnings</span><strong>{summary?.warnings ?? 0}</strong></div><div><span>Informational</span><strong>{summary?.informational ?? 0}</strong></div><div><span>Unsupported</span><strong>{summary?.unsupported_files ?? 0}</strong></div><div><span>Expected skips</span><strong>{summary?.skipped_files ?? 0}</strong></div></div>
      {summary?.diagnostics.length ? <div className="insight-card-list">{summary.diagnostics.map((diagnostic, index) => <div key={`${diagnostic.type}-${diagnostic.path}-${index}`}><CircleAlert size={17} /><div><strong>{diagnostic.level.toUpperCase()} · {diagnostic.type}</strong><small>{diagnostic.category.replaceAll('_', ' ')} · {diagnostic.message}</small>{diagnostic.path && <small>{diagnostic.path}</small>}</div></div>)}</div> : <div className="positive-insight"><ShieldCheck size={18} /><div><strong>No scanner diagnostics</strong><small>{summary?.skipped_files ? `${summary.skipped_files} expected exclusions were applied.` : 'Semgrep completed without parser errors, warnings, or scanner failures.'}</small></div></div>}
    </Section>
    <Section title="Severity summary" description="Findings grouped by Semgrep severity.">
      {severities.length ? <div className="security-severity-grid">{severities.map(([severity, count]) => <div key={severity}><Badge tone={severityTone(severity)}>{severity}</Badge><strong>{count}</strong></div>)}</div> : <div className="positive-insight"><ShieldCheck size={18} /><div><strong>No security findings</strong><small>Semgrep returned no findings for this scan.</small></div></div>}
    </Section>
    <Section title="Findings" description={`${scan.findings.length} persisted finding${scan.findings.length === 1 ? '' : 's'} from the JSON report.`}>
      {scan.findings.length ? <div className="table-card"><div className="table-scroll"><table><thead><tr><th>Severity</th><th>Rule</th><th>Location</th><th>CWE / OWASP</th><th>Message</th></tr></thead><tbody>{scan.findings.map((finding) => <tr key={finding.id}><td><Badge tone={severityTone(finding.severity)}>{finding.severity}</Badge></td><td><strong>{finding.rule_id}</strong></td><td><strong>{finding.file}</strong><small>Line {finding.line}</small></td><td><span>{[...finding.cwe, ...finding.owasp].join(' · ') || '—'}</span></td><td><span>{finding.message}</span></td></tr>)}</tbody></table></div></div> : <Empty title="No findings detected" detail="The scan completed without identifying security findings." />}
    </Section>
  </div>
}

function TestCaseGroups({ tests }: { tests: TestCase[] }) {
  const state = useAppState()
  const verification = new Map(state.artifacts.verification?.results.map((item) => [item.test_case_id, item]))
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [category, setCategory] = useState('all')
  const [priority, setPriority] = useState('all')
  const [status, setStatus] = useState('all')
  const filtered = tests.filter((test) =>
    (category === 'all' || test.category === category)
    && (priority === 'all' || test.priority === priority)
    && (status === 'all' || verification.get(test.id)?.status === status))
  const groups = filtered.reduce<Record<string, TestCase[]>>((all, test) => {
    const group = testGroup(test)
    all[group] = [...(all[group] ?? []), test]
    return all
  }, {})
  const toggle = (id: string) => setExpanded((current) => { const next = new Set(current); if (next.has(id)) next.delete(id); else next.add(id); return next })
  return <div className="test-groups"><div className="test-filters"><label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="all">All categories</option>{[...new Set(tests.map((test) => test.category))].map((value) => <option key={value}>{value}</option>)}</select></label><label>Priority<select value={priority} onChange={(event) => setPriority(event.target.value)}><option value="all">All priorities</option>{[...new Set(tests.map((test) => test.priority))].map((value) => <option key={value}>{value}</option>)}</select></label><label>Verification<select value={status} onChange={(event) => setStatus(event.target.value)}><option value="all">All statuses</option><option>Verified</option><option>Partial</option><option>Failed</option></select></label><span>{filtered.length} of {tests.length} tests</span></div>{Object.entries(groups).map(([group, groupTests]) => <section className="test-group" key={group}><header><div className="group-icon"><Code2 size={18} /></div><div><h2>{group.replaceAll('_', ' ')}</h2><p>{groupTests.length} test case{groupTests.length === 1 ? '' : 's'}</p></div><Badge>{groupTests.filter((test) => verification.get(test.id)?.status === 'Verified').length} verified</Badge></header><div className="test-card-list">{groupTests.map((test) => { const result = verification.get(test.id); const confidence = confidenceLabel(result?.confidence); const open = expanded.has(test.id); return <article className={`test-card ${open ? 'expanded' : ''}`} key={test.id}><button className="test-card-summary" aria-expanded={open} onClick={() => toggle(test.id)}><span className={`test-status-dot ${result?.status?.toLowerCase() ?? 'pending'}`} /><div><div className="test-title-line"><strong>{test.title}</strong><code>{test.id}</code></div><p>{test.description}</p><div className="test-badges"><Badge tone={tone(result?.status)}>{result?.status ?? 'Pending'}</Badge><Badge>{test.priority}</Badge><Badge>{test.category}</Badge>{result?.verification_path && <Badge>{result.verification_path}</Badge>}<span className={`confidence-bars level-${confidence.level}`}><i /><i /><i /></span><small>{confidence.label}</small></div></div>{open ? <ChevronUp size={18} /> : <ChevronDown size={18} />}</button>{open && <div className="test-card-details"><div><h3>Test steps</h3><ol>{test.steps.map((step, index) => <li key={`${test.id}-step-${index}`}>{step}</li>)}</ol></div><div><h3>Expected results</h3><ul>{test.expected_results.map((expected, index) => <li key={`${test.id}-expected-${index}`}>{expected}</li>)}</ul></div>{result && <div className="evidence-panel"><h3>Verification details</h3><p><strong>{result.verification_path ?? 'Rule-Based'}</strong> · {confidence.label}</p>{result.findings.map((finding) => <span key={finding.check} className={`finding-${finding.status.toLowerCase()}`}><CheckCircle2 size={14} /><span><strong>{finding.check.replaceAll('_', ' ')}</strong>{finding.detail}</span></span>)}<h3>Source evidence</h3>{result.evidence.length ? result.evidence.map((item, index) => <span key={`${item.file}-${item.line}-${index}`}><Code2 size={14} /><span><strong>{item.file}{item.line ? `:${item.line}` : ''}</strong>{item.detail}</span></span>) : <p>No direct source references were returned.</p>}</div>}</div>}</article> })}</div></section>)}{!filtered.length && <Empty title="No matching tests" detail="Adjust the category, priority, or verification filters." />}</div>
}

export function TestCasesPage() {
  const state = useAppState()
  const tests = state.artifacts.generation?.generated_test_cases ?? []
  const verification = state.artifacts.verification
  const project = state.projects.find((item) => item.id === state.activeProjectId)
  return <div className="page"><PageHeader title="Test Cases" subtitle={project ? `Final verified suite for ${project.name}.` : 'Generated and verified test cases.'} action={tests.length ? <Button variant="secondary" onClick={() => download(`${project?.name ?? 'project'}-test-cases`, state.artifacts.generation)}><Download size={16} /> Export tests</Button> : undefined} />
    <ActiveProjectGate>{state.artifactsLoading ? <ResultSkeleton /> : tests.length ? <><div className="metrics three"><MetricCard icon={TestTube2} title="Generated tests" value={tests.length} helper="Final optimized suite" /><MetricCard icon={ShieldCheck} title="Verified" value={verification?.summary.verified ?? 0} helper="Confirmed against source" /><MetricCard icon={Gauge} title="Quality score" value={state.artifacts.quality ? `${state.artifacts.quality.final_score}%` : '—'} helper="After automatic optimization" /></div><Section title="Final test suite" description="Grouped by feature with evidence and confidence at a glance."><TestCaseGroups tests={tests} /></Section></> : <Empty title="No test cases yet" detail="This project has no completed analysis. Add a new project from the Dashboard or choose another project." action={<Button onClick={() => state.openUpload('zip')}>Add a project</Button>} />}</ActiveProjectGate>
  </div>
}

export function ReportsPage() {
  const state = useAppState()
  const navigate = useNavigate()
  const quality = state.artifacts.quality
  const verification = state.artifacts.verification
  const generation = state.artifacts.generation
  const understanding = state.artifacts.understanding?.result
  const security = state.artifacts.securityScan
  const project = state.projects.find((item) => item.id === state.activeProjectId)
  const coverage = quality?.quality_evaluation.dimension_scores.coverage ?? generation?.coverage_summary.requirement_coverage ?? 0
  const feedbackMissing = quality?.quality_evaluation.feedback.missing_categories
  const missingCoverage = Array.isArray(feedbackMissing) ? feedbackMissing.filter((item): item is string => typeof item === 'string') : []
  const recommendations = quality?.quality_evaluation.recommendations ?? []
  const riskCount = (understanding?.ambiguities?.length ?? 0) + (verification?.summary.failed ?? 0)
  const exports = [
    ['Security scan', 'security-scan', security],
    ['Generated test cases', 'test-cases', generation],
    ['Verification results', 'verification', verification],
    ['Coverage and quality', 'quality-report', quality],
  ] as const
  return <div className="page"><PageHeader title="Reports" subtitle={project ? `Quality and verification results for ${project.name}.` : 'Final coverage, quality, and export options.'} action={quality && state.activeProjectId ? <div className="header-actions"><RegenerateStage4Action projectId={state.activeProjectId} /><Button onClick={() => navigate(`/runtime-validation/${state.activeProjectId}`)}><ShieldCheck size={16} /> Runtime Validation</Button></div> : undefined} />
    <ActiveProjectGate>{state.artifactsLoading ? <ResultSkeleton /> : quality && verification && generation ? <>
      <section className="ai-summary"><div className="ai-summary-head"><span><BrainCircuit size={21} /></span><div><small>AI project brief</small><h2>{understanding?.project_summary || 'Project analysis complete'}</h2></div><Badge tone="success">Analysis complete</Badge></div><p>{understanding?.architecture || 'The project was analyzed and converted into an optimized, verified test suite.'}</p><div className="summary-insights"><span><Layers3 size={16} /><strong>{understanding?.components?.length ?? 0}</strong> modules analyzed</span><span><TestTube2 size={16} /><strong>{generation.total_after_deduplication}</strong> tests generated</span><span><Gauge size={16} /><strong>{quality.final_score}%</strong> quality</span><span><CircleAlert size={16} /><strong>{riskCount}</strong> risks to review</span></div></section>
      <div className="report-dashboard"><article className="score-card"><div className="score-ring" style={{ '--score': `${quality.final_score * 3.6}deg` } as CSSProperties}><div><strong>{quality.final_score}</strong><span>Quality</span></div></div><div><Badge tone={quality.quality_evaluation.threshold_met ? 'success' : 'warning'}>{quality.quality_evaluation.threshold_met ? 'Target met' : 'Review suggested'}</Badge><h3>Overall test quality</h3><p>Improved by {quality.improvement_metrics.score_delta.toFixed(1)} points across {quality.iterations} iteration{quality.iterations === 1 ? '' : 's'}.</p></div></article>
        <article className="coverage-card"><div className="card-icon"><Target size={20} /></div><span>Coverage</span><strong>{Math.round(coverage)}%</strong><div className="coverage-track"><i style={{ width: `${Math.min(100, coverage)}%` }} /></div><small>{missingCoverage.length ? `${missingCoverage.length} areas need attention` : 'No missing categories reported'}</small></article>
        <article className="report-number-card"><div className="card-icon success"><CheckCircle2 size={20} /></div><span>Verified tests</span><strong>{verification.summary.verified}</strong><small>{verification.summary.partial} partial · {verification.summary.failed} failed</small></article>
        <article className="report-number-card"><div className="card-icon"><TestTube2 size={20} /></div><span>Generated tests</span><strong>{generation.total_after_deduplication}</strong><small>{generation.total_generated - generation.total_after_deduplication} duplicates removed</small></article>
      </div>
      <div className="report-grid"><Section title="Quality dimensions" description="Final static-analysis scores after automatic regeneration. Runtime performance requires execution and is not scored here."><div className="dimension-list">{Object.entries(quality.quality_evaluation.dimension_scores).filter(([name]) => name !== 'performance').map(([name, value]) => <div key={name}><span>{name.replaceAll('_', ' ')}</span><strong>{value}%</strong><div><i style={{ width: `${value}%` }} /></div></div>)}</div></Section>
        <Section title="Security scan" description={`Semgrep JSON report across ${security?.summary?.files_scanned ?? 0} scanned files.`}><div className="insight-card-list">{security?.findings.length ? security.findings.slice(0, 20).map((finding) => <div key={finding.id}><CircleAlert size={17} /><div><strong>{finding.severity} · {finding.rule_id}</strong><small>{finding.file}:{finding.line} · {finding.message}</small>{(finding.cwe.length > 0 || finding.owasp.length > 0) && <small>{[...finding.cwe, ...finding.owasp].join(' · ')}</small>}</div></div>) : <div className="positive-insight"><ShieldCheck size={18} /><div><strong>No security findings</strong><small>Semgrep returned no findings for this scan.</small></div></div>}</div></Section>
        <Section title="Coverage gaps" description="Areas the AI recommends reviewing next."><div className="insight-card-list">{missingCoverage.length ? missingCoverage.map((item) => <div key={item}><CircleAlert size={17} /><div><strong>{item}</strong><small>Additional scenarios may improve coverage.</small></div></div>) : <div className="positive-insight"><CheckCircle2 size={18} /><div><strong>No missing categories reported</strong><small>The configured coverage target is represented.</small></div></div>}</div></Section></div>
      <div className="report-grid"><Section title="AI recommendations" description="Actionable guidance from the final evaluation."><div className="recommendation-list">{recommendations.length ? recommendations.map((recommendation, index) => <div key={`${recommendation}-${index}`}><span><Lightbulb size={16} /></span><p>{recommendation}</p></div>) : <div className="positive-insight"><CheckCircle2 size={18} /><div><strong>No additional recommendations</strong><small>The quality evaluator returned no outstanding actions.</small></div></div>}</div></Section>
        <Section title="Export workspace" description="Download final persisted artifacts as JSON."><div className="export-card-grid">{exports.map(([label, filename, data]) => <button key={label} onClick={() => download(`${project?.name ?? 'project'}-${filename}`, data)}><span><Download size={17} /></span><div><strong>{label}</strong><small>JSON export</small></div><ArrowRight size={16} /></button>)}</div></Section></div>
    </> : <Empty title="No report available" detail="A report appears when analysis and quality optimization complete." action={<Button onClick={() => navigate('/projects')}>Choose project</Button>} />}</ActiveProjectGate>
  </div>
}

export function HistoryPage() {
  const state = useAppState()
  return <div className="page"><PageHeader title="History" subtitle="Recent project and analysis activity." />
    <div className="two-col"><Section title="Recent activity">{state.activities.length ? <div className="activity-list">{state.activities.map((activity) => <div key={activity.id}><HistoryIcon size={17} /><div><strong>{activity.label}</strong><small>{activity.detail}</small></div><time>{activity.at.toLocaleString()}</time></div>)}</div> : <Empty title="No recent activity" detail="New uploads and completed analyses will appear here." />}</Section>
      <Section title="Project history">{state.projects.length ? <div className="simple-list">{state.projects.slice(0, 8).map((project) => <div key={project.id}><span className="list-icon">{project.source_type === 'GITHUB' ? <FolderGit2 size={17} /> : <FolderKanban size={17} />}</span><div><strong>{project.name}</strong><small>{new Date(project.updated_at).toLocaleString()}</small></div><Badge tone={tone(project.status)}>{project.status}</Badge></div>)}</div> : <Empty title="No projects" detail="Your project history is empty." />}</Section></div>
  </div>
}

export function SettingsPage() {
  const [status, setStatus] = useState('Checking…')
  useEffect(() => { api.health().then(() => setStatus('Healthy')).catch(() => setStatus('Unavailable')) }, [])
  return <div className="page narrow"><PageHeader title="Settings" subtitle="Interface preferences and service availability." /><Section title="API status"><div className="settings-row"><div><strong>Backend service</strong><small>Connection to the TestForge API</small></div><Badge tone={status === 'Healthy' ? 'success' : 'danger'}>{status}</Badge></div></Section><Section title="About"><div className="settings-row"><div><strong>Automatic quality optimization</strong><small>Test suites are regenerated until the configured server threshold is met.</small></div><BarChart3 size={20} /></div></Section></div>
}
