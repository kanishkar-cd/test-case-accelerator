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

function downloadText(name: string, value: string) {
  const url = URL.createObjectURL(new Blob([value], { type: 'text/x-python' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `${name}.py`
  link.click()
  URL.revokeObjectURL(url)
}

function stage3ItemLabel(group: string, item: object, index: number) {
  const value = item as Record<string, unknown>
  if (group === 'Endpoints') return `${String(value.method ?? '')} ${String(value.route ?? '')}`.trim()
  if (group === 'Request Models') return `${String(value.request_model ?? value.request_type ?? `Request ${index + 1}`)} (${projectRelativePath(value.file)})`
  if (group === 'Response Models') return `${String(value.response_model ?? value.response_type ?? `Response ${index + 1}`)} (${projectRelativePath(value.file)})`
  if (group === 'Exceptions') {
    if (typeof value.name === 'string') return value.name
    const exceptions = value.exceptions
    return Array.isArray(exceptions) ? exceptions.join(', ') : `Exception ${index + 1}`
  }
  if (group === 'Semgrep Findings') return String(value.rule_id ?? value.message ?? `Finding ${index + 1}`)
  const label = String(value.qualified_name ?? value.name ?? value.module ?? value.path ?? value.symbol ?? `Item ${index + 1}`)
  return group === 'Functions' ? `${label} (${projectRelativePath(value.file)})` : label
}

function projectRelativePath(value: unknown): string {
  if (typeof value !== 'string' || !value) return unavailable
  const normalized = value.replaceAll('\\', '/')
  const marker = '/source/'
  return normalized.includes(marker) ? normalized.split(marker).at(-1) ?? normalized : normalized.replace(/^source\//, '')
}

function flattenExceptions(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(flattenExceptions)
  if (typeof value !== 'string') return []
  return value.split(',').map((item) => item.trim()).filter(Boolean)
}

function isRepositoryTestFile(value: unknown): boolean {
  const path = projectRelativePath(value).toLowerCase()
  const parts = path.split('/')
  const file = parts.at(-1) ?? ''
  return parts.some((part) => part === 'test' || part === 'tests' || part === 'spec' || part === 'specs')
    || file.startsWith('test_')
    || file.includes('.test.')
    || file.includes('.spec.')
}

function stringValues(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String).filter(Boolean) : []
}

function symbolName(value: unknown): string {
  return String(value ?? '').split('.').at(-1) ?? ''
}

function patchLabel(value: string): string {
  const normalized = value.toLowerCase()
  if (/jwt|encode|decode|token/.test(normalized)) return 'JWT encoder'
  if (/password|verify_password|hash/.test(normalized)) return 'Password verifier'
  if (/session|get_db|database|\bdb\b/.test(normalized)) return 'Database session'
  if (/repository|repo/.test(normalized)) return 'Repository'
  if (/\b(copy|update)\b/.test(normalized)) return 'Repository'
  if (/utcnow|datetime|clock|\btime\b/.test(normalized)) return 'Clock'
  if (/uploadfile|upload_file/.test(normalized)) return 'UploadFile'
  if (/path|file|open|unlink|remove/.test(normalized)) return 'Filesystem'
  if (/client|request|http/.test(normalized)) return 'HTTP client'
  if (/depend|override/.test(normalized)) return 'Dependency injection'
  return value
}

function generatedCodeIndicators(code: string, category: string, isAsync: boolean) {
  return {
    mocks: /\b(MagicMock|AsyncMock|Mock|monkeypatch|patch)\b/.test(code),
    assertions: /\bassert\b/.test(code),
    exception: /pytest\.raises|exception/i.test(code) || /exception/i.test(category),
    boundary: /boundary/i.test(category),
    security: /security/i.test(category),
    async: isAsync || /async\s+def|await\s+/.test(code),
    parameterized: /parametrize/.test(code),
  }
}

function verificationRecommendation(check: string): string {
  if (check === 'duplicate') return 'Merge only semantically equivalent tests that target the same production symbol, behavior, and category.'
  if (/assert|behavior|return/.test(check)) return 'Align the generated assertion with the cited source behavior.'
  if (/source|file|symbol|evidence/.test(check)) return 'Resolve the source target and provide direct file and symbol evidence.'
  if (/dependency|import/.test(check)) return 'Correct the dependency or import target using the source contract.'
  if (/exception/.test(check)) return 'Align the expected exception with the exceptions declared by Stage 3.'
  return `Review ${check.replaceAll('_', ' ')} using the cited deterministic evidence.`
}

const unavailable = 'Not Available'

function displayArtifact(value: unknown): string {
  if (value == null || value === '') return unavailable
  if (Array.isArray(value)) return value.length ? value.join(', ') : 'None detected'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function readableRuleName(ruleId: string): string {
  const raw = ruleId.split('.').at(-1) ?? ruleId
  return raw.split(/[-_]/).filter((part) => !['python', 'security', 'rule'].includes(part.toLowerCase())).map((part) => part.toLowerCase() === 'jwt' ? 'JWT' : part.charAt(0).toUpperCase() + part.slice(1)).join(' ')
}

function findingRecommendation(metadata: Record<string, unknown>, message: string): unknown {
  const native = metadataValue(metadata, '_testforge_native_remediation')
  if (native) return native
  const direct = metadataValue(metadata, 'recommendation', 'remediation', 'fix')
  if (direct) return direct
  const consider = message.match(/\bConsider\s+(.+?)(?:\r?\n|$)/i)?.[1]?.trim()
  if (!consider) return undefined
  if (/jwt/i.test(message) && /hardcod/i.test(message) && /environment variable/i.test(consider)) {
    return 'Move the JWT secret into environment variables or another secure secret-management mechanism instead of hardcoding credentials.'
  }
  return `Consider ${consider}`
}

function metadataValue(
  value: Record<string, unknown> | undefined,
  ...keys: string[]
): unknown {
  if (!value) return undefined
  for (const key of keys) {
    if (value[key] != null && value[key] !== '') return value[key]
  }
  return undefined
}

function ArtifactField({ label, value }: { label: string; value: unknown }) {
  return <div><dt>{label}</dt><dd>{displayArtifact(value)}</dd></div>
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
  return <Navigate to={`/processing/${id}`} replace />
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
  const project = state.projects.find((item) => item.id === id)
  const securityScan = state.artifacts.securityScan
  const dependency = state.artifacts.dependency
  const projectMetadata = project?.ingestion_metadata ?? undefined
  const dependencyAnalysis = dependency?.analysis ?? {}
  const dependencyFiles = dependency?.files ?? []
  const entryPoints = dependencyFiles.filter((file) => file.is_entry_point).map((file) => file.path)
  const configurationFiles = dependencyFiles.filter((file) => /(^|\/)(pyproject\.toml|requirements[^/]*\.txt|setup\.(py|cfg)|package\.json|tsconfig[^/]*\.json|[^/]+\.(ya?ml|ini|cfg|toml|json))$/i.test(file.path)).map((file) => file.path)
  const dependencyGroups = (dependencyAnalysis.dependency_groups ?? {}) as Record<string, string[]>
  const stage3Functions = (stage3?.functions ?? []) as Array<Record<string, unknown>>
  const stage3Targets = (stage3?.test_targets ?? []) as Array<Record<string, unknown>>
  const productionFunctions = stage3Functions.filter((item) => !isRepositoryTestFile(item.file))
  const productionTargets = stage3Targets.filter((item) => !isRepositoryTestFile(item.file))
  const ignoredTestFiles = [...new Set([
    ...stage3Functions.filter((item) => isRepositoryTestFile(item.file)).map((item) => projectRelativePath(item.file)),
    ...stage3Targets.filter((item) => isRepositoryTestFile(item.file)).map((item) => projectRelativePath(item.file)),
  ])].sort()
  const uniqueImports = [...new Set((stage3?.imports ?? []).map((item) => String(item.module ?? '').trim()).filter(Boolean))].sort()
  const repositoryBehavior = (stage3?.repository_behavior ?? {}) as Record<string, unknown>
  const behaviorSideEffects = (repositoryBehavior.side_effects ?? {}) as Record<string, unknown>
  const behaviorExceptions = (repositoryBehavior.exceptions ?? {}) as Record<string, unknown>
  const callGraph = (stage3?.call_graph ?? []) as Array<Record<string, unknown>>
  const endpointRecords = (stage3?.api_endpoints ?? []) as unknown as Array<Record<string, unknown>>
  const classRecords = (stage3?.classes ?? []) as Array<Record<string, unknown>>
  const requestModels = (stage3?.api_endpoints ?? []).filter((item) => item.request_model ?? item.request_type)
  const responseModels = (stage3?.api_endpoints ?? []).filter((item) => item.response_model ?? item.response_type)
  const exceptionValues = [...new Set(productionFunctions.flatMap((item) => flattenExceptions(item.exceptions)))]
  const targetKeys = new Set(productionTargets.map((target) => `${projectRelativePath(target.file)}:${String(target.symbol ?? target.name ?? '')}`))
  const eligibleFunctions = productionFunctions.filter((item) => targetKeys.has(`${projectRelativePath(item.file)}:${String(item.name ?? item.symbol ?? '')}`))
  const excludedFunctions = productionFunctions.filter((item) => !eligibleFunctions.includes(item)).map((item) => {
    const name = String(item.name ?? item.symbol ?? 'Unknown function')
    const decorators = Array.isArray(item.decorators) ? item.decorators.map(String) : []
    const reason = name === '__init__' ? 'constructor' : name.startsWith('_') ? 'private helper' : decorators.some((value) => /validator/i.test(value)) ? 'validator function' : decorators.some((value) => /property/i.test(value)) ? 'property' : 'not selected as an executable runtime target'
    return { name, file: projectRelativePath(item.file), reason }
  })
  const behaviorRows = productionFunctions.map((item) => {
    const name = String(item.qualified_name ?? item.name ?? 'Unknown function')
    const shortName = String(item.name ?? name)
    const relatedEdges = callGraph.filter((edge) => [name, shortName].includes(String(edge.caller ?? '')))
    const endpoint = endpointRecords.find((candidate) => [name, shortName].includes(String(candidate.handler ?? '')))
    return {
      name,
      file: projectRelativePath(item.file),
      calls: stringValues(item.calls).length ? stringValues(item.calls) : relatedEdges.map((edge) => String(edge.callee ?? '')).filter(Boolean),
      returns: item.return_type == null ? [] : [String(item.return_type)],
      exceptions: flattenExceptions(item.exceptions).length
        ? flattenExceptions(item.exceptions)
        : flattenExceptions(behaviorExceptions[name] ?? behaviorExceptions[shortName]),
      dependencies: stringValues(endpoint?.dependencies),
      sideEffects: stringValues(item.side_effects).length
        ? stringValues(item.side_effects)
        : stringValues(behaviorSideEffects[name] ?? behaviorSideEffects[shortName]),
    }
  }).filter((item) => item.calls.length || item.returns.length || item.exceptions.length || item.dependencies.length || item.sideEffects.length)
  const stage3Groups = stage3 ? [
    ['Modules', stage3.modules ?? []],
    ['Imports', uniqueImports.map((module) => ({ module }))],
    ['Functions', productionFunctions],
    ['Classes', stage3.classes ?? []],
    ['Endpoints', stage3.api_endpoints ?? []],
    ['Request Models', requestModels],
    ['Response Models', responseModels],
    ['SQLAlchemy Models', (stage3.classes ?? stage3.data_models ?? []).filter((item) => Array.isArray(item.sqlalchemy_model_usage) && item.sqlalchemy_model_usage.length > 0)],
    ['Exceptions', exceptionValues.map((name) => ({ name }))],
    ['Test Targets', productionTargets],
    ['Semgrep Findings', stage3.security_findings ?? []],
  ] as const : []
  const rawStage3Json = understanding ? JSON.stringify(understanding, null, 2) : ''
  const stage4Generation = state.artifacts.generation
  const stage4Tests = stage4Generation?.generated_test_cases ?? []
  const stage4Categories = stage4Tests.reduce<Record<string, number>>((counts, test) => ({ ...counts, [test.category]: (counts[test.category] ?? 0) + 1 }), {})
  const generatedPytest = stage4Tests.map((test) => test.unit_test?.generated_code).filter((code): code is string => Boolean(code)).join('\n\n')
  const stage4Duration = job?.logs?.find((line) => line.startsWith('Stage 4 generation duration:'))?.split(':').slice(1).join(':').trim() ?? unavailable
  const coverageTargets = (productionTargets.length ? productionTargets : productionFunctions).reduce<Array<{ file: string; symbol: string }>>((items, target) => {
    const candidate = { file: projectRelativePath(target.file), symbol: symbolName(target.symbol ?? target.name ?? target.qualified_name) }
    return candidate.symbol && !items.some((item) => item.file === candidate.file && item.symbol === candidate.symbol) ? [...items, candidate] : items
  }, [])
  const coveredTargets = coverageTargets.filter((target) => stage4Tests.some((test) => {
    const testFile = projectRelativePath(test.unit_test?.file ?? test.traceability?.file ?? test.traceability?.source_file ?? test.traceability?.target_file)
    const testSymbol = symbolName(test.unit_test?.symbol ?? test.traceability?.symbol ?? test.traceability?.target ?? test.traceability?.target_symbol)
    return target.symbol === testSymbol && (testFile === unavailable || target.file === testFile || target.file.endsWith(`/${testFile}`) || testFile.endsWith(`/${target.file}`))
  }))
  const stage4Coverage = coverageTargets.length ? Math.min(100, Math.round((coveredTargets.length / coverageTargets.length) * 10000) / 100) : 0
  const duplicateTestsRemoved = Math.max(0, (stage4Generation?.total_generated ?? 0) - (stage4Generation?.total_after_deduplication ?? 0))
  const categoryTotal = (pattern: RegExp) => Object.entries(stage4Categories).filter(([name]) => pattern.test(name)).reduce((total, [, count]) => total + count, 0)
  const uniqueCategoryTargets = (pattern: RegExp) => new Set(stage4Tests.filter((test) => pattern.test(test.category)).map((test) => symbolName(test.unit_test?.symbol ?? test.traceability?.symbol ?? test.traceability?.target ?? test.traceability?.target_symbol)).filter(Boolean)).size
  const stage5Verification = state.artifacts.verification
  const verificationResults = stage5Verification?.results ?? []
  const verificationByTest = new Map(verificationResults.map((result) => [result.test_case_id, result]))
  const verificationTotal = verificationResults.length
  const verificationCoverage = verificationTotal ? Math.round(((stage5Verification?.summary.verified ?? 0) / verificationTotal) * 10000) / 100 : 0
  const averageConfidence = verificationTotal ? Math.round((verificationResults.reduce((total, result) => total + (result.confidence <= 1 ? result.confidence * 100 : result.confidence), 0) / verificationTotal) * 100) / 100 : 0
  const verificationDuration = job?.logs?.find((line) => line.startsWith('Verification duration:'))?.split(':').slice(1).join(':').trim() ?? unavailable
  const metricPercent = (passed: number, total: number) => total ? Math.round((passed / total) * 10000) / 100 : 100
  const tracedResults = verificationResults.filter((result) => result.evidence.length > 0).length
  const behaviorChecks = verificationResults.flatMap((result) => result.findings).filter((finding) => /behavior|return|exception|side.effect/i.test(finding.check))
  const exceptionTests = stage4Tests.filter((test) => /exception/i.test(test.category))
  const securityTests = stage4Tests.filter((test) => /security/i.test(test.category))
  const boundaryTests = stage4Tests.filter((test) => /boundary/i.test(test.category))
  const verifiedCategoryCount = (tests: typeof stage4Tests) => tests.filter((test) => verificationByTest.get(test.id)?.status === 'Verified').length
  const maintainableTests = stage4Tests.filter((test) => /\bassert\b/.test(test.unit_test?.generated_code ?? '')).length
  const semanticCorrectness = verificationTotal ? Math.round((((stage5Verification?.summary.verified ?? 0) + ((stage5Verification?.summary.partial ?? 0) * 0.5)) / verificationTotal) * 10000) / 100 : 0
  const duplicateVerificationCount = verificationResults.filter((result) => result.findings.some((finding) => finding.check === 'duplicate' && finding.status !== 'Verified')).length
  const securityStatusCounts = securityTests.reduce((counts, test) => { const status = verificationByTest.get(test.id)?.status ?? 'Failed'; return { ...counts, [status]: (counts[status] ?? 0) + 1 } }, {} as Record<string, number>)
  const securitySemanticCoverage = securityTests.length ? Math.round((((securityStatusCounts.Verified ?? 0) + ((securityStatusCounts.Partial ?? 0) * 0.5)) / securityTests.length) * 10000) / 100 : 100
  const groupedVerificationFindings = verificationResults.flatMap((result) => result.findings.filter((finding) => finding.status !== 'Verified').map((finding) => ({ ...finding, testId: result.test_case_id }))).reduce<Array<{ check: string; detail: string; status: 'Partial' | 'Failed'; testIds: string[] }>>((groups, finding) => { const existing = groups.find((group) => group.check === finding.check && group.detail === finding.detail); if (existing) { existing.testIds.push(finding.testId); return groups } return [...groups, { check: finding.check, detail: finding.detail, status: finding.status as 'Partial' | 'Failed', testIds: [finding.testId] }] }, [])
  const finalRecommendation = (stage5Verification?.summary.failed ?? 0) > 0 ? 'REGENERATE TESTS' : (stage5Verification?.summary.partial ?? 0) > 0 ? 'REVIEW REQUIRED' : 'READY FOR QUALITY OPTIMIZATION'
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
    <header className="assistant-header"><div className={`assistant-avatar ${job.status}`}><Bot size={26} /></div><div><span className="assistant-presence"><i /> TestForge AI · {job.status === 'running' ? 'Working' : job.status === 'complete' ? 'Complete' : 'Waiting'}</span><h1>{job.projectName}</h1></div><Badge tone={job.status === 'failed' ? 'danger' : job.status === 'complete' ? 'success' : 'info'}>{job.status === 'paused' ? 'waiting' : job.status}</Badge></header>
    <section className="assistant-message"><div className="message-icon"><Sparkles size={18} /></div><div><span>Current task</span><h2>{job.status === 'failed' ? 'I need your attention' : job.status === 'complete' ? (job.kind === 'security_scan' ? 'Your security report is ready' : 'Your verified test suite is ready') : job.stage}</h2><p>{job.status === 'running' ? (job.kind === 'security_scan' ? 'Semgrep is checking the uploaded source for security findings. Test generation has not started.' : 'I’m reading your project, checking assumptions against source evidence, and improving weak coverage automatically. No action is needed.') : job.status === 'complete' ? (job.kind === 'security_scan' ? 'The scan is saved. Opening the Security Report for your review.' : 'I’ve saved the optimized test suite and quality report. Opening your workspace now.') : 'Everything completed so far is saved. You can return to the project at any time.'}</p></div></section>
    {job.status === 'failed' && job.error && <ErrorNotice message={job.error} />}
    <div className="assistant-stats"><div><Gauge size={18} /><span>Progress<strong>{job.progress}%</strong></span></div><div><Clock3 size={18} /><span>Estimated time<strong>{job.estimatedTime}</strong></span></div><div><TrendingUp size={18} /><span>{job.retryAttempt ? 'Retry attempt' : 'Quality iteration'}<strong>{job.retryAttempt || job.iteration || 'Preparing'}</strong></span></div></div>
    {job.resumedStage && <p className="muted">Resumed stage: {job.resumedStage.replaceAll('_', ' ')}</p>}
    <div className="progress-track assistant-progress" aria-label={`${job.progress}% complete`}><i style={{ width: `${job.progress}%` }} /></div>
    {job.currentStage === 'stage_1' && project && <section className="stage-output-card validation-output"><h2>Stage 1 — Project Ingestion</h2><dl>
      <ArtifactField label="Project Name" value={project.name} />
      <ArtifactField label="Project ID" value={project.id} />
      <ArtifactField label="Upload Source" value={project.source_type} />
      <ArtifactField label="Upload Time" value={project.created_at} />
      <ArtifactField label="Processing Time" value={metadataValue(projectMetadata, 'processing_time', 'processing_time_ms', 'duration_ms')} />
      <ArtifactField label="Workspace ID" value={metadataValue(projectMetadata, 'workspace_id')} />
      <ArtifactField label="Workspace Path" value={project.storage_path} />
      <ArtifactField label="Project Root" value={metadataValue(projectMetadata, 'project_root', 'root_path')} />
      <ArtifactField label="ZIP File Name" value={metadataValue(projectMetadata, 'zip_file_name', 'archive_name', 'file_name')} />
      <ArtifactField label="ZIP Size" value={metadataValue(projectMetadata, 'zip_size', 'archive_size', 'upload_size')} />
      <ArtifactField label="Extracted Size" value={metadataValue(projectMetadata, 'extracted_size')} />
      <ArtifactField label="Total Files" value={metadataValue(projectMetadata, 'total_files', 'file_count')} />
      <ArtifactField label="Total Directories" value={metadataValue(projectMetadata, 'total_directories', 'directory_count')} />
      <ArtifactField label="Source File Count" value={metadataValue(projectMetadata, 'source_file_count')} />
      <ArtifactField label="Configuration File Count" value={metadataValue(projectMetadata, 'configuration_file_count')} />
      <ArtifactField label="Test File Count" value={metadataValue(projectMetadata, 'test_file_count')} />
      <ArtifactField label="Ignored File Count" value={metadataValue(projectMetadata, 'ignored_file_count')} />
      <ArtifactField label="Detected Languages" value={metadataValue(projectMetadata, 'detected_languages')} />
      <ArtifactField label="Repository Type" value={metadataValue(projectMetadata, 'repository_type')} />
      <ArtifactField label="Entry Point Candidates" value={metadataValue(projectMetadata, 'entry_points', 'entry_point_candidates')} />
      <ArtifactField label="Current Status" value={project.status} />
    </dl><details className="raw-debug-panel"><summary>Complete Stage 1 response</summary><pre>{JSON.stringify(project, null, 2)}</pre></details></section>}
    {job.currentStage === 'stage_2' && <section className="stage-output-card validation-output"><h2>Stage 1 Ingestion Metadata</h2><dl>
      <ArtifactField label="Project Name" value={project?.name} /><ArtifactField label="Project ID" value={project?.id} /><ArtifactField label="Upload Source" value={project?.source_type} /><ArtifactField label="Upload Time" value={project?.created_at} /><ArtifactField label="Processing Time" value={metadataValue(projectMetadata, 'processing_time_ms')} /><ArtifactField label="Workspace ID" value={metadataValue(projectMetadata, 'workspace_id')} /><ArtifactField label="Workspace Path" value={metadataValue(projectMetadata, 'workspace_path')} /><ArtifactField label="Project Root" value={metadataValue(projectMetadata, 'project_root')} /><ArtifactField label="ZIP File Name" value={metadataValue(projectMetadata, 'zip_file_name')} /><ArtifactField label="ZIP Size" value={metadataValue(projectMetadata, 'zip_size')} /><ArtifactField label="Extracted Size" value={metadataValue(projectMetadata, 'extracted_size')} /><ArtifactField label="Total Files" value={metadataValue(projectMetadata, 'total_files')} /><ArtifactField label="Total Directories" value={metadataValue(projectMetadata, 'total_directories')} /><ArtifactField label="Source File Count" value={metadataValue(projectMetadata, 'source_file_count')} /><ArtifactField label="Configuration File Count" value={metadataValue(projectMetadata, 'configuration_file_count')} /><ArtifactField label="Test File Count" value={metadataValue(projectMetadata, 'test_file_count')} /><ArtifactField label="Ignored File Count" value={metadataValue(projectMetadata, 'ignored_file_count')} /><ArtifactField label="Detected Languages" value={metadataValue(projectMetadata, 'detected_languages')} /><ArtifactField label="Repository Type" value={metadataValue(projectMetadata, 'repository_type')} /><ArtifactField label="Entry Point Candidates" value={metadataValue(projectMetadata, 'entry_point_candidates')} /><ArtifactField label="Current Status" value={project?.status} />
    </dl><details className="raw-debug-panel"><summary>View Raw Stage 1 JSON</summary><pre>{project ? JSON.stringify(project, null, 2) : unavailable}</pre></details><h2>Project Overview</h2><dl>
      <ArtifactField label="Primary Language" value={dependencyAnalysis.primary_language} />
      <ArtifactField label="Secondary Languages" value={dependencyAnalysis.secondary_languages} />
      <ArtifactField label="Backend Framework" value={dependencyAnalysis.backend_framework} />
      <ArtifactField label="Frontend Framework" value={dependencyAnalysis.frontend_framework} />
      <ArtifactField label="Runtime" value={dependencyAnalysis.runtime} />
      <ArtifactField label="Repository Type" value={dependencyAnalysis.repository_type ?? metadataValue(projectMetadata, 'repository_type')} />
      <ArtifactField label="Architecture Style" value={dependencyAnalysis.architecture_style ?? 'Unknown'} />
      <ArtifactField label="Entry Point" value={dependencyAnalysis.entry_points ?? entryPoints} />
      <ArtifactField label="Dependency Count" value={dependencyAnalysis.dependency_count} />
      <ArtifactField label="Module Count" value={dependencyAnalysis.module_count} />
      <ArtifactField label="Source File Count" value={dependencyAnalysis.source_file_count} />
      <ArtifactField label="Configuration Files" value={dependencyAnalysis.configuration_files ?? configurationFiles} />
      <ArtifactField label="Test Files" value={dependencyAnalysis.test_file_count} />
      <ArtifactField label="Dependency Status" value={dependency?.status} />
    </dl><h2>Dependency Discovery</h2>{Object.keys(dependencyGroups).length ? <div className="dependency-groups">{Object.entries(dependencyGroups).map(([group, items]) => <section key={group}><h3>{group}</h3><ul className="artifact-list">{items.map((item) => <li key={item}>{item}</li>)}</ul></section>)}</div> : <p>None detected</p>}
    <h2>Project Structure</h2><dl><ArtifactField label="Entry Point" value={dependencyAnalysis.entry_points} /><ArtifactField label="Architecture Flow" value={dependencyAnalysis.project_structure} /><ArtifactField label="Detected Modules / Packages" value={dependencyAnalysis.modules} /></dl>
    <h2>Security Scan</h2><dl>
      <ArtifactField label="Scan Status" value={securityScan?.status} />
      <ArtifactField label="Rules Executed" value={securityScan?.summary?.rules_executed ?? 'Unknown'} />
      <ArtifactField label="Files Scanned" value={securityScan?.summary?.files_scanned} />
      <ArtifactField label="Findings Count" value={securityScan?.summary?.total_findings} />
      <ArtifactField label="Engine" value={securityScan?.summary?.engine} />
      <ArtifactField label="Engine Version" value={securityScan?.summary?.engine_version} />
      <ArtifactField label="Duration" value={securityScan?.summary?.duration_ms == null ? undefined : `${securityScan.summary.duration_ms} ms`} />
      <ArtifactField label="Critical" value={securityScan?.summary?.by_severity?.CRITICAL ?? 0} />
      <ArtifactField label="High" value={securityScan?.summary?.by_severity?.HIGH ?? securityScan?.summary?.by_severity?.ERROR ?? 0} />
      <ArtifactField label="Medium" value={securityScan?.summary?.by_severity?.MEDIUM ?? securityScan?.summary?.by_severity?.WARNING ?? 0} />
      <ArtifactField label="Low" value={securityScan?.summary?.by_severity?.LOW ?? securityScan?.summary?.by_severity?.INFO ?? 0} />
    </dl><h3>Security Findings</h3>{securityScan?.findings.length ? <div className="finding-debug-list">{securityScan.findings.map((finding) => <article key={finding.id}><dl>
      <ArtifactField label="Severity" value={finding.severity} />
      <ArtifactField label="Rule ID" value={finding.rule_id} />
      <ArtifactField label="Rule Name" value={metadataValue(finding.metadata, 'rule_name', 'name', 'short_name') ?? readableRuleName(finding.rule_id)} />
      <ArtifactField label="File" value={finding.file} />
      <ArtifactField label="Line" value={finding.line} />
      <ArtifactField label="Message" value={finding.message} />
      <ArtifactField label="Recommendation" value={findingRecommendation(finding.metadata, finding.message)} />
      <ArtifactField label="Likelihood" value={metadataValue(finding.metadata, 'likelihood')} />
      <ArtifactField label="Impact" value={metadataValue(finding.metadata, 'impact')} />
      <ArtifactField label="Confidence" value={metadataValue(finding.metadata, 'confidence')} />
      <ArtifactField label="CWE" value={finding.cwe} />
      <ArtifactField label="OWASP" value={finding.owasp} />
      <ArtifactField label="Reference Links" value={metadataValue(finding.metadata, 'references', 'reference', 'source-rule-url')} />
      <ArtifactField label="Finding Metadata" value={finding.metadata} />
    </dl></article>)}</div> : <p>{unavailable}</p>}
    <details className="raw-debug-panel"><summary>View Raw Semgrep JSON</summary><pre>{securityScan?.summary?.raw_semgrep_json ? JSON.stringify(securityScan.summary.raw_semgrep_json, null, 2) : unavailable}</pre></details>
    <h2>Stage Summary</h2><ul className="stage-summary"><li>✓ Dependency discovery completed</li><li>✓ Security scan completed</li><li>✓ {securityScan?.summary?.files_scanned ?? 0} files scanned</li><li>✓ {Number(dependencyAnalysis.dependency_count ?? 0)} dependencies discovered</li><li>✓ {securityScan?.summary?.total_findings ?? 0} security findings</li></ul>
    <details className="raw-debug-panel"><summary>Complete dependency discovery response</summary><pre>{dependency ? JSON.stringify(dependency, null, 2) : unavailable}</pre></details></section>}
    {job.currentStage === 'stage_3' && understanding && stage3 && <section className="stage3-analysis">
      <button className="stage3-analysis-head" aria-expanded={stage3Open} onClick={() => setStage3Open((open) => !open)}><span><Code2 size={18} /><strong>Stage 3 Analysis</strong></span>{stage3Open ? <ChevronUp size={18} /> : <ChevronDown size={18} />}</button>
      {stage3Open && <div className="stage3-analysis-body">
        <div className="stage3-analysis-grid">{stage3Groups.map(([label, items]) => <div key={label}><span>{label}</span><strong>{items.length}</strong>{items.length > 0 && <small>{items.slice(0, 8).map((item, index) => stage3ItemLabel(label, item, index)).join(' · ')}{items.length > 8 ? ` · +${items.length - 8} more` : ''}</small>}</div>)}</div>
        <h3>Functions and Source Locations</h3><div className="stage3-source-list">{productionFunctions.map((item, index) => <div key={`${projectRelativePath(item.file)}-${String(item.qualified_name ?? item.name)}-${index}`}><strong>{String(item.qualified_name ?? item.name ?? `Function ${index + 1}`)}</strong><small>{projectRelativePath(item.file)}</small></div>)}</div>
        <h3>Classes and Origins</h3><div className="stage3-source-list">{classRecords.length ? classRecords.map((item, index) => <div key={`${projectRelativePath(item.file)}-${String(item.qualified_name ?? item.name)}-${index}`}><strong>{String(item.qualified_name ?? item.name ?? `Class ${index + 1}`)}</strong><small>{projectRelativePath(item.file)}</small></div>) : <p>None detected</p>}</div>
        <h3>API Endpoints and Origins</h3><div className="stage3-source-list">{endpointRecords.length ? endpointRecords.map((item, index) => <div key={`${projectRelativePath(item.file)}-${String(item.method)}-${String(item.route)}-${index}`}><strong>{String(item.method ?? 'HTTP')} {String(item.route ?? 'Unknown route')}</strong><small>{projectRelativePath(item.file)}</small></div>) : <p>None detected</p>}</div>
        <h3>Request Models and Origins</h3><div className="stage3-source-list">{requestModels.length ? requestModels.map((item, index) => <div key={`request-${index}`}><strong>{item.request_model ?? item.request_type}</strong><small>{projectRelativePath(item.file)}</small></div>) : <p>None detected</p>}</div>
        <h3>Response Models and Origins</h3><div className="stage3-source-list">{responseModels.length ? responseModels.map((item, index) => <div key={`response-${index}`}><strong>{item.response_model ?? item.response_type}</strong><small>{projectRelativePath(item.file)}</small></div>) : <p>None detected</p>}</div>
        <h3>Unique Imports</h3><p><strong>{uniqueImports.length} total unique imports</strong></p>{uniqueImports.length ? <ul className="stage3-value-list">{uniqueImports.map((item) => <li key={item}>{item}</li>)}</ul> : <p>None detected</p>}
        <h3>Exceptions</h3>{exceptionValues.length ? <ul className="stage3-value-list">{exceptionValues.map((item) => <li key={item}>{item}</li>)}</ul> : <p>None detected</p>}
        <h3>Ignored Test Files</h3>{ignoredTestFiles.length ? <ul className="stage3-value-list">{ignoredTestFiles.map((file) => <li key={file}><strong>{file}</strong><small>Existing repository test file</small></li>)}</ul> : <p>None detected</p>}
        <h3>Repository Behavior</h3>{behaviorRows.length ? <div className="stage3-behavior-list">{behaviorRows.map((item, index) => <article key={`${item.file}-${item.name}-${index}`}><strong>{item.name}</strong><small>{item.file}</small>{item.calls.length > 0 && <p><b>Calls:</b> {item.calls.join(', ')}</p>}{item.returns.length > 0 && <p><b>Returns:</b> {item.returns.join(', ')}</p>}{item.exceptions.length > 0 && <p><b>Exceptions:</b> {item.exceptions.join(', ')}</p>}{item.dependencies.length > 0 && <p><b>Dependencies:</b> {item.dependencies.join(', ')}</p>}{item.sideEffects.length > 0 && <p><b>Side effects / writes:</b> {item.sideEffects.join(', ')}</p>}</article>)}</div> : <p>Not Available</p>}
        <details className="raw-debug-panel"><summary>Function Call Relationships</summary>{callGraph.length ? <div className="stage3-call-list">{callGraph.map((edge, index) => <div key={`${String(edge.caller)}-${String(edge.callee)}-${index}`}><strong>{String(edge.caller ?? 'Unknown caller')}</strong><span>↓</span><strong>{String(edge.callee ?? 'Unknown callee')}</strong><small>{projectRelativePath(edge.file)}</small></div>)}</div> : <p>None detected</p>}</details>
        <h3>Test Target Eligibility</h3><p><strong>{eligibleFunctions.length} / {productionFunctions.length} eligible</strong></p>{excludedFunctions.length > 0 && <><p>Excluded:</p><ul className="stage3-value-list">{excludedFunctions.map((item, index) => <li key={`${item.file}-${item.name}-${index}`}><strong>{item.name}</strong> — {item.reason}<small>{item.file}</small></li>)}</ul></>}
        <h3>Stage 3 Summary</h3><ul className="stage-summary"><li>✓ {stage3.modules?.length ?? 0} modules analyzed</li><li>✓ {productionFunctions.length} production functions discovered</li><li>✓ {stage3.classes?.length ?? 0} classes discovered</li><li>✓ {stage3.api_endpoints?.length ?? 0} API endpoints discovered</li><li>✓ {productionTargets.length} executable unit-test targets</li><li>✓ {ignoredTestFiles.length} existing repository test files excluded from the validation view</li><li>✓ {stage3.security_findings?.length ?? 0} security findings carried forward</li><li>{stage3.repository_behavior ? '✓ Repository behavior extracted' : 'Repository behavior: Not Available'}</li><li>{stage3.call_graph ? '✓ Call graph generated' : 'Call graph: Not Available'}</li><li>{stage3.dependency_graph ? '✓ Dependency graph generated' : 'Dependency graph: Not Available'}</li><li>Ready for Stage 4</li></ul>
        <div className="stage3-actions"><Button variant="secondary" onClick={() => setJsonOpen((open) => !open)}><Eye size={15} /> View JSON</Button><Button variant="secondary" onClick={() => void copyStage3()}><Clipboard size={15} /> {copied ? 'Copied' : 'Copy JSON'}</Button><Button variant="secondary" onClick={() => download(`${job.projectName}-stage-3-response`, understanding)}><Download size={15} /> Download JSON</Button></div>
        {jsonOpen && <pre className="stage3-json">{rawStage3Json}</pre>}
      </div>}
    </section>}
    {job.currentStage === 'stage_4' && stage4Generation && <section className="stage-output-card stage4-validation"><h2>Stage 4 — Generated Unit Tests</h2><div className="metrics three"><MetricCard icon={TestTube2} title="Generated tests" value={stage4Generation.total_after_deduplication} helper={`${duplicateTestsRemoved} duplicates removed`} /><MetricCard icon={Gauge} title="Production coverage" value={`${stage4Coverage}%`} helper={`${coveredTargets.length} of ${coverageTargets.length} targets`} /><MetricCard icon={Clock3} title="Generation duration" value={stage4Duration} helper="Stage 4 execution time" /></div>
      <h3>Stage Statistics</h3><dl><ArtifactField label="Production Functions" value={coverageTargets.length} /><ArtifactField label="Covered Production Targets" value={coveredTargets.length} /><ArtifactField label="Coverage Percentage" value={`${stage4Coverage}%`} /><ArtifactField label="Generated Tests" value={stage4Generation.total_after_deduplication} /><ArtifactField label="Average Tests / Function" value={coverageTargets.length ? (stage4Generation.total_after_deduplication / coverageTargets.length).toFixed(2) : '0.00'} /><ArtifactField label="Functions with Boundary Tests" value={uniqueCategoryTargets(/boundary/i)} /><ArtifactField label="Functions with Exception Tests" value={uniqueCategoryTargets(/exception/i)} /><ArtifactField label="Security Regression Tests" value={categoryTotal(/security/i)} /><ArtifactField label="Duplicate Tests Removed" value={duplicateTestsRemoved} /><ArtifactField label="Category Distribution" value={stage4Categories} /></dl>
      <h3>Stage 4 Summary</h3><ul className="stage-summary"><li>✓ Generation completed</li><li>✓ {stage4Generation.total_after_deduplication} tests generated</li><li>✓ {coveredTargets.length} production targets covered</li><li>✓ {stage4Coverage}% production coverage</li><li>✓ {categoryTotal(/positive/i)} positive tests</li><li>✓ {categoryTotal(/boundary/i)} boundary tests</li><li>✓ {categoryTotal(/exception/i)} exception tests</li><li>✓ {categoryTotal(/security/i)} security tests</li><li>✓ {duplicateTestsRemoved} duplicates removed</li><li>✓ Deterministic generation</li><li>✓ Ready for Stage 5</li></ul>
      <h3>Test Categories</h3><ul className="stage3-value-list">{Object.entries(stage4Categories).map(([category, count]) => <li key={category}><strong>{category}</strong> — {count}</li>)}</ul>
      <h3>Generated Test Cases</h3><div className="stage4-test-list">{stage4Tests.map((test) => {
        const traceability = test.traceability ?? {}
        const source = projectRelativePath(test.unit_test?.file ?? traceability.file ?? traceability.source_file ?? traceability.target_file)
        const targetSymbol = symbolName(test.unit_test?.symbol ?? traceability.symbol ?? traceability.target ?? traceability.target_symbol)
        const fn = productionFunctions.find((item) => symbolName(item.name ?? item.qualified_name) === targetSymbol && (projectRelativePath(item.file) === source || source === unavailable))
        const calls = stringValues(fn?.calls).length ? stringValues(fn?.calls) : callGraph.filter((edge) => symbolName(edge.caller) === targetSymbol).map((edge) => String(edge.callee ?? '')).filter(Boolean)
        const endpoint = endpointRecords.find((item) => symbolName(item.handler) === targetSymbol)
        const dependencies = stringValues(endpoint?.dependencies)
        const exceptions = flattenExceptions(fn?.exceptions ?? behaviorExceptions[String(fn?.qualified_name ?? targetSymbol)] ?? behaviorExceptions[targetSymbol])
        const sideEffects = stringValues(fn?.side_effects).length ? stringValues(fn?.side_effects) : stringValues(behaviorSideEffects[String(fn?.qualified_name ?? targetSymbol)] ?? behaviorSideEffects[targetSymbol])
        const sourceResolved = source !== unavailable
        const symbolResolved = Boolean(fn && targetSymbol)
        const behaviorResolved = Boolean(fn && (calls.length || fn.return_type || exceptions.length || dependencies.length || sideEffects.length))
        const confidence = sourceResolved && symbolResolved && behaviorResolved && callGraph.length ? 'High' : sourceResolved && symbolResolved ? 'Medium' : 'Low'
        const fixtures = test.unit_test?.fixture_names ?? []
        const patches = [...new Set((test.unit_test?.patches ?? []).map(patchLabel))]
        const code = test.unit_test?.generated_code ?? ''
        const indicators = generatedCodeIndicators(code, test.category, Boolean(test.unit_test?.is_async))
        const relatedSecurity = (stage3?.security_findings ?? []).filter((finding) => {
          const findingFile = projectRelativePath(finding.file)
          return sourceResolved && findingFile !== unavailable && (findingFile === source || findingFile.endsWith(`/${source}`) || source.endsWith(`/${findingFile}`))
        })
        return <article key={test.id}><strong>{test.title}</strong><small>{test.id}</small><p>{test.description}</p><div className="quality-badges">{indicators.mocks && <Badge tone="success">✓ Uses mocks</Badge>}{indicators.assertions && <Badge tone="success">✓ Has assertions</Badge>}{indicators.exception && <Badge>✓ Exception tested</Badge>}{indicators.boundary && <Badge>✓ Boundary tested</Badge>}{indicators.security && <Badge tone="warning">✓ Security regression</Badge>}{indicators.async && <Badge>✓ Async</Badge>}{indicators.parameterized && <Badge>✓ Parameterized</Badge>}</div><dl><ArtifactField label="Category" value={test.category} /><ArtifactField label="Target Function" value={targetSymbol || 'Fallback target'} /><ArtifactField label="Source" value={sourceResolved ? source : 'Source resolved through fallback metadata'} /><ArtifactField label="Confidence" value={confidence} /><ArtifactField label="Fixtures" value={fixtures.length ? fixtures : 'No fixtures required'} /><ArtifactField label="Patch Targets" value={patches.length ? patches : 'No patches required'} /></dl>
          <h4>Behavior Verified</h4><dl><ArtifactField label="Calls" value={calls.length ? calls : 'No calls detected'} /><ArtifactField label="Dependencies" value={dependencies.length ? dependencies : 'No dependencies detected'} /><ArtifactField label="Exceptions" value={exceptions.length ? exceptions : 'No exceptions detected'} /><ArtifactField label="Return Type" value={fn?.return_type ?? 'No return value declared'} /><ArtifactField label="Side Effects" value={sideEffects.length ? sideEffects : 'No side effects detected'} /></dl>
          <h4>Deterministic Evidence</h4><dl><ArtifactField label="Source" value={sourceResolved ? source : 'Fallback source metadata'} /><ArtifactField label="Function" value={targetSymbol || 'Fallback target'} /><ArtifactField label="Calls" value={calls.length ? calls : 'No calls detected'} /><ArtifactField label="Returns" value={fn?.return_type ?? 'No return value declared'} /><ArtifactField label="Raises" value={exceptions.length ? exceptions : 'No exceptions detected'} /><ArtifactField label="Side Effects" value={sideEffects.length ? sideEffects : 'No side effects detected'} /></dl>
          {relatedSecurity.length > 0 && <><h4>Security Source</h4><div className="security-trace-list">{relatedSecurity.map((finding, index) => <dl key={`${String(finding.rule_id)}-${index}`}><ArtifactField label="Semgrep Rule" value={finding.rule_id} /><ArtifactField label="Severity" value={finding.severity} /><ArtifactField label="Reason" value={finding.message ?? readableRuleName(String(finding.rule_id ?? 'Security finding'))} /><ArtifactField label="Origin" value={`${projectRelativePath(finding.file)}${finding.line ? `:${finding.line}` : ''}`} /></dl>)}</div></>}
          <details className="raw-debug-panel"><summary>Generated Pytest Preview</summary><div className="pytest-preview"><p><strong>Arrange:</strong> {fixtures.length ? `Fixtures: ${fixtures.join(', ')}` : 'No fixtures required'}; {patches.length ? `Mocks: ${patches.join(', ')}` : 'no mocks required'}</p><p><strong>Act:</strong> Execute {targetSymbol || 'generated target'}</p><p><strong>Assert:</strong> {indicators.assertions ? 'Generated assertions present' : 'No explicit assert statement detected'}</p><p><strong>Mocks:</strong> {indicators.mocks ? 'Mock usage detected' : 'No mock usage required'}</p><p><strong>Assertions:</strong> {indicators.exception ? 'Exception outcome verified' : 'Return behavior verified'}</p><pre>{code || 'Generated code is not present in this Stage 4 artifact.'}</pre></div></details>
        </article>
      })}</div>
      <div className="stage3-actions"><Button variant="secondary" disabled={!generatedPytest} onClick={() => downloadText(`${job.projectName}-generated-tests`, generatedPytest)}><Download size={15} /> Download Generated Pytest</Button><Button variant="secondary" onClick={() => download(`${job.projectName}-stage-4-response`, stage4Generation)}><Download size={15} /> Download Stage 4 JSON</Button></div>
    </section>}
    {job.currentStage === 'stage_5' && stage5Verification && stage4Generation && <section className="stage-output-card stage5-validation"><h2>Stage 5 — Semantic Verification</h2>
      <h3>Verification Summary</h3><div className="metrics three"><MetricCard icon={ShieldCheck} title="Verified Tests" value={stage5Verification.summary.verified} helper="Behavior confirmed" /><MetricCard icon={CircleAlert} title="Partially Verified" value={stage5Verification.summary.partial} helper="Manual review recommended" /><MetricCard icon={X} title="Failed Verification" value={stage5Verification.summary.failed} helper="Behavior mismatch" /><MetricCard icon={Gauge} title="Verification Coverage" value={`${verificationCoverage}%`} helper={`${verificationTotal} tests evaluated`} /><MetricCard icon={TrendingUp} title="Average Confidence" value={`${averageConfidence}%`} helper="Deterministic verification confidence" /><MetricCard icon={Clock3} title="Verification Duration" value={verificationDuration} helper="Stage 5 execution time" /></div>
      <h3>Test-by-Test Verification</h3><div className="stage5-test-list">{stage4Tests.map((test) => {
        const result = verificationByTest.get(test.id)
        const traceability = test.traceability ?? {}
        const source = projectRelativePath(test.unit_test?.file ?? traceability.file ?? traceability.source_file)
        const target = symbolName(test.unit_test?.symbol ?? traceability.symbol ?? traceability.target ?? traceability.target_symbol)
        const fn = productionFunctions.find((item) => symbolName(item.name ?? item.qualified_name) === target && (projectRelativePath(item.file) === source || source === unavailable))
        const calls = stringValues(fn?.calls).length ? stringValues(fn?.calls) : callGraph.filter((edge) => symbolName(edge.caller) === target).map((edge) => String(edge.callee ?? '')).filter(Boolean)
        const endpoint = endpointRecords.find((item) => symbolName(item.handler) === target)
        const exceptions = flattenExceptions(fn?.exceptions ?? behaviorExceptions[String(fn?.qualified_name ?? target)] ?? behaviorExceptions[target])
        const sideEffects = stringValues(fn?.side_effects).length ? stringValues(fn?.side_effects) : stringValues(behaviorSideEffects[String(fn?.qualified_name ?? target)] ?? behaviorSideEffects[target])
        const security = (stage3?.security_findings ?? []).filter((finding) => projectRelativePath(finding.file) === source)
        const confidence = result ? (result.confidence <= 1 ? result.confidence * 100 : result.confidence) : 0
        const reason = result?.findings.find((finding) => finding.status !== 'Verified' && finding.check !== 'duplicate')?.detail ?? result?.findings.find((finding) => finding.status !== 'Verified')?.detail ?? result?.findings[0]?.detail ?? (result?.status === 'Verified' ? 'Assertions match the source behavior and deterministic evidence.' : 'Verification result unavailable.')
        const inferredReturn = traceability.return_type ?? traceability.inferred_return ?? traceability.returns
        const returnInformation = fn?.return_type ? `Explicit return annotation: ${String(fn.return_type)}` : inferredReturn ? `Inferred return: ${String(inferredReturn)}` : fn?.has_return === false ? 'No return statement detected' : 'No return annotation; return behavior is inferred from source evidence'
        const expectedException = test.unit_test?.expected_exception ?? (exceptions.length ? exceptions.join(', ') : 'No exception declared by Stage 3')
        return <article key={test.id}><header><div><strong>{test.id}</strong><small>{test.title}</small></div><Badge tone={tone(result?.status)}>{result?.status ?? 'Failed'}</Badge></header><dl><ArtifactField label="Target Function" value={target || 'Unresolved target'} /><ArtifactField label="Source File" value={source} /><ArtifactField label="Category" value={test.category} /><ArtifactField label="Confidence" value={`${Math.round(confidence * 100) / 100}%`} /><ArtifactField label="Reason" value={reason} /></dl>
          <h4>Source Evidence</h4><dl><ArtifactField label="Function" value={target || 'Unresolved target'} /><ArtifactField label="Calls" value={calls.length ? calls : 'No calls detected'} /><ArtifactField label="Returns" value={returnInformation} /><ArtifactField label="Exceptions" value={exceptions.length ? exceptions : 'No exceptions declared by Stage 3'} /><ArtifactField label="Dependencies" value={stringValues(endpoint?.dependencies).length ? stringValues(endpoint?.dependencies) : 'No dependencies detected'} /><ArtifactField label="Side Effects" value={sideEffects.length ? sideEffects : 'No side effects detected'} /></dl>
          <h4>Assertion Validation</h4><div className="assertion-comparison"><div><strong>Expected return / behavior</strong><p>{test.expected_results.join('; ')}</p></div><div><strong>Observed verification</strong><p>{result?.findings.map((finding) => `${finding.check}: ${finding.detail}`).join('; ') || 'No verification findings returned.'}</p></div><div><strong>Expected exception</strong><p>{expectedException}</p></div><div><strong>Observed exceptions</strong><p>{exceptions.join(', ') || 'No source exceptions detected'}</p></div><div><strong>Expected side effects</strong><p>{sideEffects.join(', ') || 'No side effects expected'}</p></div><div><strong>Observed evidence</strong><p>{result?.evidence.map((item) => `${projectRelativePath(item.file)}${item.line ? `:${item.line}` : ''} — ${item.detail}`).join('; ') || 'No direct evidence returned'}</p></div></div>
          <h4>Traceability</h4><div className="traceability-chain"><strong>{test.id}</strong><span>↓</span><strong>{target || 'Unresolved Stage 3 function'}</strong>{security.map((finding, index) => <span className="trace-step" key={`${String(finding.rule_id)}-${index}`}>↓<strong>{readableRuleName(String(finding.rule_id ?? 'Security finding'))}</strong></span>)}<span>↓</span><strong>{source}</strong></div>
        </article>
      })}</div>
      <h3>Security Verification</h3>{(stage3?.security_findings ?? []).length ? <div className="security-verification-list">{(stage3?.security_findings ?? []).map((finding, index) => { const source = projectRelativePath(finding.file); const matchingTests = securityTests.filter((test) => projectRelativePath(test.unit_test?.file ?? test.traceability?.file ?? test.traceability?.source_file) === source); const verified = verifiedCategoryCount(matchingTests); const partial = matchingTests.filter((test) => verificationByTest.get(test.id)?.status === 'Partial').length; const failed = matchingTests.filter((test) => verificationByTest.get(test.id)?.status === 'Failed').length; const coverage = matchingTests.length ? Math.round(((verified + (partial * 0.5)) / matchingTests.length) * 10000) / 100 : 0; return <dl key={`${String(finding.rule_id)}-${index}`}><ArtifactField label="Rule" value={finding.rule_id} /><ArtifactField label="Affected Function" value={finding.function ?? finding.symbol ?? 'File-level finding'} /><ArtifactField label="Generated Security Tests" value={matchingTests.map((test) => test.id)} /><ArtifactField label="Verified / Partial / Failed" value={`${verified} / ${partial} / ${failed}`} /><ArtifactField label="Verification Result" value={matchingTests.length && verified === matchingTests.length ? 'Verified' : matchingTests.length ? 'Review Required' : 'No matching security test'} /><ArtifactField label="Semantic Coverage" value={`${coverage}%`} /></dl> })}</div> : <p>No Stage 2 security findings were carried into this analysis.</p>}
      <h3>Verification Findings</h3>{groupedVerificationFindings.length ? <div className="verification-findings">{groupedVerificationFindings.map((finding) => <details key={`${finding.check}-${finding.detail}`}><summary><strong>{finding.check.replaceAll('_', ' ')}</strong> — {finding.testIds.length} affected test{finding.testIds.length === 1 ? '' : 's'}</summary><dl><ArtifactField label="Severity" value={finding.status === 'Failed' ? 'High' : 'Medium'} /><ArtifactField label="Problem" value={finding.detail} /><ArtifactField label="Affected Tests" value={finding.testIds} /><ArtifactField label="Recommendation" value={verificationRecommendation(finding.check)} /></dl></details>)}</div> : <p>No verification problems detected.</p>}
      <h3>Quality Metrics</h3><dl><ArtifactField label="Semantic Correctness" value={`${semanticCorrectness}%`} /><ArtifactField label="Verification Pass Rate" value={`${verificationCoverage}%`} /><ArtifactField label="Traceability" value={`${metricPercent(tracedResults, verificationTotal)}%`} /><ArtifactField label="Behavior Match" value={`${metricPercent(behaviorChecks.filter((finding) => finding.status === 'Verified').length, behaviorChecks.length)}%`} /><ArtifactField label="Exception Coverage" value={`${metricPercent(verifiedCategoryCount(exceptionTests), exceptionTests.length)}%`} /><ArtifactField label="Security Coverage" value={`${securitySemanticCoverage}% (${securityStatusCounts.Verified ?? 0} verified, ${securityStatusCounts.Partial ?? 0} partial, ${securityStatusCounts.Failed ?? 0} failed)`} /><ArtifactField label="Boundary Coverage" value={`${metricPercent(verifiedCategoryCount(boundaryTests), boundaryTests.length)}%`} /><ArtifactField label="Duplicate Tests" value={duplicateVerificationCount} /><ArtifactField label="Maintainability" value={`${metricPercent(maintainableTests, stage4Tests.length)}%`} /></dl>
      <div className={`stage5-recommendation ${finalRecommendation === 'READY FOR QUALITY OPTIMIZATION' ? 'ready' : 'review'}`}><strong>{finalRecommendation}</strong><p>{finalRecommendation === 'READY FOR QUALITY OPTIMIZATION' ? 'Every generated test passed semantic verification and is ready for Stage 6.' : finalRecommendation === 'REVIEW REQUIRED' ? 'Some tests are partially verified and should be reviewed before optimization.' : 'At least one generated test does not match the source behavior and should be regenerated.'}</p></div>
      <h3>Downloads</h3><div className="stage3-actions"><Button variant="secondary" onClick={() => download(`${job.projectName}-verified-tests`, stage4Tests.filter((test) => verificationByTest.get(test.id)?.status === 'Verified'))}><Download size={15} /> Verified Tests JSON</Button><Button variant="secondary" onClick={() => download(`${job.projectName}-verification-report`, stage5Verification)}><Download size={15} /> Verification Report JSON</Button><Button variant="secondary" onClick={() => download(`${job.projectName}-verification-summary`, { ...stage5Verification.summary, verification_coverage: verificationCoverage, average_confidence: averageConfidence, duration: verificationDuration, recommendation: finalRecommendation })}><Download size={15} /> Verification Summary</Button></div>
    </section>}
    {(job.currentStage === 'stage_1' || job.currentStage === 'stage_2' || job.currentStage === 'stage_4' || job.currentStage === 'stage_5') && <section className="stage-logs"><h2>Complete Stage {Number(job.currentStage.slice(-1))} Logs</h2><pre>{job.logs?.length ? job.logs.join('\n') : unavailable}</pre></section>}
    {job.status === 'paused' && project && (job.currentStage === 'stage_4' ? <div className="stage-approval-actions"><Button onClick={() => state.continuePipeline(project)}><ArrowRight size={15} /> Continue to Stage 5</Button></div> : job.currentStage === 'stage_5' ? <div className="stage-approval-actions"><Button onClick={() => state.continuePipeline(project)}><ArrowRight size={15} /> Continue to Stage 6</Button></div> : job.currentStage === 'stage_6' ? <div className="stage-approval-actions"><Button onClick={() => state.continuePipeline(project)}><ArrowRight size={15} /> Continue to Stage 7</Button></div> : job.nextStage ? <div className="stage-approval-actions"><Button onClick={() => state.approveNextStage(project)}><ArrowRight size={15} /> Continue to Stage {Number(job.nextStage.slice(-1))}</Button></div> : null)}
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
              if (job.currentStage) state.approveNextStage(project)
              else if (job.kind === 'security_scan') state.retrySecurityScan(project)
              else state.resumePipeline(project)
            }
          }}
        >
          {job.stage.startsWith('Resuming') ? 'Resuming...' : 'Retry'}
        </Button>
        {!job.currentStage && <Button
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
        </Button>}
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
    state.approveNextStage(project)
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
      action={<div className="header-actions"><Button variant="secondary" onClick={() => download(`${project?.name ?? 'project'}-security-scan`, scan)}><Download size={16} /> Download JSON</Button>{scan.status === 'failed' && project && <Button variant="secondary" onClick={() => { state.approveNextStage(project); navigate(`/processing/${project.id}`) }}>Retry Stage 2</Button>}<Button disabled={scan.status !== 'completed'} onClick={proceed}>Continue to Stage 3 <ArrowRight size={16} /></Button></div>}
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
