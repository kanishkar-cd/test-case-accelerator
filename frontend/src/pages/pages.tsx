import { useEffect, useState, type ReactNode } from 'react'
import { ArrowRight, BarChart3, CheckCircle2, Clock3, Download, FileArchive, FolderGit2, FolderKanban, Gauge, GitBranch, History as HistoryIcon, Search, ShieldCheck, TestTube2, Upload } from 'lucide-react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { TestCase } from '../api/types'
import { Badge, Button, Empty, ErrorNotice, Loading, MetricCard, PageHeader, Section } from '../components/ui'
import { useAppState } from '../state/app-state'

const tone = (status?: string) => status === 'Verified' || status === 'READY' || status === 'complete' ? 'success' : status === 'Failed' || status === 'FAILED' || status === 'failed' ? 'danger' : status === 'Partial' || status === 'PROCESSING' ? 'warning' : 'info'
const pipelineStages = ['Project added', 'Dependencies analyzed', 'Code understood', 'Tests generated', 'Tests verified', 'Quality optimized', 'Results saved']

function download(name: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${name}.json`
  anchor.click()
  URL.revokeObjectURL(url)
}

function ActiveProjectGate({ children }: { children: ReactNode }) {
  const state = useAppState()
  const navigate = useNavigate()
  return state.activeProjectId ? <>{children}</> : <Empty title="Choose a project" detail="Select a project to view its saved results." action={<Button onClick={() => navigate('/projects')}>View projects</Button>} />
}

export function Dashboard() {
  const state = useAppState()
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
    </div>
  </div>
}

export function Projects() {
  const state = useAppState()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const filtered = state.projects.filter((project) => project.name.toLowerCase().includes(query.toLowerCase()))
  const selectProject = (id: string) => { state.setActiveProjectId(id); navigate('/test-cases') }
  return <div className="page"><PageHeader title="Projects" subtitle="Browse previous projects and reopen their saved test results." action={<div className="header-actions"><Button variant="secondary" onClick={() => state.openUpload('github')}><GitBranch size={16} /> Import GitHub</Button><Button onClick={() => state.openUpload('zip')}><Upload size={16} /> Upload ZIP</Button></div>} />
    <div className="table-card"><div className="table-tools"><div className="search-field"><Search size={17} /><input aria-label="Search projects" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search projects" /></div><span>{filtered.length} projects</span></div>
      {filtered.length ? <div className="table-scroll"><table><thead><tr><th>Project</th><th>Source</th><th>Status</th><th>Last updated</th><th /></tr></thead><tbody>{filtered.map((project) => <tr key={project.id} className="clickable-row" onClick={() => selectProject(project.id)}><td><strong>{project.name}</strong><small>{project.description || 'No description'}</small></td><td><span className="source-type">{project.source_type === 'GITHUB' ? <GitBranch size={15} /> : <FileArchive size={15} />}{project.source_type === 'GITHUB' ? 'GitHub' : 'ZIP archive'}</span></td><td><Badge tone={tone(project.status)}>{project.status}</Badge></td><td>{new Date(project.updated_at).toLocaleString()}</td><td><ArrowRight size={17} /></td></tr>)}</tbody></table></div> : <Empty title="No projects found" detail={query ? 'Try a different search.' : 'Upload a ZIP or import a GitHub repository to get started.'} />}
    </div>
  </div>
}

export function ProjectRedirect() {
  const { id = '' } = useParams()
  const state = useAppState()
  useEffect(() => { if (id) state.setActiveProjectId(id) }, [id])
  return <Navigate to="/test-cases" replace />
}

export function ProcessingPage() {
  const { id = '' } = useParams()
  const state = useAppState()
  const navigate = useNavigate()
  const job = state.jobs[id]
  useEffect(() => { if (id && state.activeProjectId !== id) state.setActiveProjectId(id) }, [id])
  useEffect(() => { if (job?.status === 'complete') { const timer = window.setTimeout(() => navigate('/test-cases', { replace: true }), 700); return () => window.clearTimeout(timer) } }, [job?.status, navigate])
  if (!job) return <div className="page narrow"><PageHeader title="Loading saved results" subtitle="Checking the latest analysis for this project." /><Loading /></div>
  const completeSteps = Math.min(pipelineStages.length, Math.floor(job.progress / (100 / pipelineStages.length)))
  return <div className="processing-page"><div className="processing-card">
    <div className={`processing-icon ${job.status}`}><Gauge size={28} /></div>
    <span className="processing-kicker">{job.projectName}</span>
    <h1>{job.status === 'failed' ? 'We couldn’t finish the analysis' : job.status === 'complete' ? 'Your test suite is ready' : job.stage}</h1>
    <p>{job.status === 'running' ? 'You can leave this page open while TestForge works through your project.' : job.status === 'complete' ? 'Opening your generated test cases now.' : 'Your completed stages have been saved. You can return to the project later.'}</p>
    {job.status === 'failed' && job.error && <ErrorNotice message={job.error} />}
    <div className="progress-head"><span>Overall progress</span><strong>{job.progress}%</strong></div>
    <div className="progress-track" aria-label={`${job.progress}% complete`}><i style={{ width: `${job.progress}%` }} /></div>
    <div className="stage-list">{pipelineStages.map((stage, index) => <div key={stage} className={index < completeSteps || job.status === 'complete' ? 'done' : index === completeSteps && job.status === 'running' ? 'active' : ''}><span>{index < completeSteps || job.status === 'complete' ? <CheckCircle2 size={17} /> : <Clock3 size={17} />}</span><strong>{stage}</strong></div>)}</div>
    {job.status === 'failed' && <Button variant="secondary" onClick={() => navigate('/projects')}>Back to projects</Button>}
  </div></div>
}

function TestCasesTable({ tests }: { tests: TestCase[] }) {
  const state = useAppState()
  const verification = new Map(state.artifacts.verification?.results.map((item) => [item.test_case_id, item]))
  return <div className="table-card"><div className="table-scroll"><table><thead><tr><th>Test case</th><th>Category</th><th>Priority</th><th>Verification</th><th>Confidence</th></tr></thead><tbody>{tests.map((test) => { const result = verification.get(test.id); return <tr key={test.id}><td><strong>{test.title}</strong><small>{test.id} · {test.description}</small></td><td>{test.category}</td><td>{test.priority}</td><td><Badge tone={tone(result?.status)}>{result?.status ?? 'Pending'}</Badge></td><td>{result ? `${Math.round(result.confidence * 100)}%` : '—'}</td></tr> })}</tbody></table></div></div>
}

export function TestCasesPage() {
  const state = useAppState()
  const tests = state.artifacts.generation?.generated_test_cases ?? []
  const verification = state.artifacts.verification
  const project = state.projects.find((item) => item.id === state.activeProjectId)
  return <div className="page"><PageHeader title="Test Cases" subtitle={project ? `Final verified suite for ${project.name}.` : 'Generated and verified test cases.'} action={tests.length ? <Button variant="secondary" onClick={() => download(`${project?.name ?? 'project'}-test-cases`, state.artifacts.generation)}><Download size={16} /> Export tests</Button> : undefined} />
    <ActiveProjectGate>{tests.length ? <><div className="metrics three"><MetricCard icon={TestTube2} title="Generated tests" value={tests.length} helper="Final optimized suite" /><MetricCard icon={ShieldCheck} title="Verified" value={verification?.summary.verified ?? 0} helper="Confirmed against source" /><MetricCard icon={Gauge} title="Quality score" value={state.artifacts.quality ? `${state.artifacts.quality.final_score}%` : '—'} helper="After automatic optimization" /></div><Section title="Final test suite" description="Only the latest saved and verified results are shown."><TestCasesTable tests={tests} /></Section></> : <Empty title="No test cases yet" detail="This project has no completed analysis. Add a new project from the Dashboard or choose another project." action={<Button onClick={() => state.openUpload('zip')}>Add a project</Button>} />}</ActiveProjectGate>
  </div>
}

export function ReportsPage() {
  const state = useAppState()
  const navigate = useNavigate()
  const quality = state.artifacts.quality
  const verification = state.artifacts.verification
  const project = state.projects.find((item) => item.id === state.activeProjectId)
  const exports = [
    ['Generated test cases', 'test-cases', state.artifacts.generation],
    ['Verification results', 'verification', verification],
    ['Coverage and quality', 'quality-report', quality],
  ] as const
  return <div className="page"><PageHeader title="Reports" subtitle={project ? `Quality and verification results for ${project.name}.` : 'Final coverage, quality, and export options.'} />
    <ActiveProjectGate>{quality && verification ? <><div className="report-hero"><div><span>Overall quality score</span><strong>{quality.final_score}</strong><small>out of 100</small></div><div className="report-summary"><p><CheckCircle2 size={18} /><span><strong>{verification.summary.verified}</strong> verified tests</span></p><p><Clock3 size={18} /><span><strong>{verification.summary.partial}</strong> partially verified</span></p><p><ShieldCheck size={18} /><span><strong>{quality.iterations}</strong> optimization iteration{quality.iterations === 1 ? '' : 's'}</span></p></div></div>
      <div className="report-grid"><Section title="Quality dimensions" description="Final scores after automatic regeneration."><div className="dimension-list">{Object.entries(quality.quality_evaluation.dimension_scores).map(([name, value]) => <div key={name}><span>{name.replaceAll('_', ' ')}</span><strong>{value}%</strong><div><i style={{ width: `${value}%` }} /></div></div>)}</div></Section><Section title="Export results" description="Download the final saved artifacts as JSON."><div className="export-list">{exports.map(([label, filename, data]) => <div key={label}><span className="list-icon"><Download size={17} /></span><div><strong>{label}</strong><small>JSON · Ready</small></div><Button variant="secondary" onClick={() => download(`${project?.name ?? 'project'}-${filename}`, data)}>Download</Button></div>)}</div></Section></div></> : <Empty title="No report available" detail="A report appears when analysis and quality optimization complete." action={<Button onClick={() => navigate('/projects')}>Choose project</Button>} />}</ActiveProjectGate>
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
