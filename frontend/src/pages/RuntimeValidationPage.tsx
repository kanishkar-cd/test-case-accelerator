import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, Clock3, Play, RefreshCw, ShieldCheck, SkipForward, Timer, TriangleAlert, XCircle } from 'lucide-react'
import { useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { RuntimeTestStatus, RuntimeValidationReport, RuntimeValidationRun, RuntimeValidationStatus } from '../api/types'
import { Badge, Button, Empty, ErrorNotice, Loading, MetricCard, PageHeader, Section } from '../components/ui'
import { useAppState } from '../state/app-state'

const DEFAULT_BASE_URL = 'http://127.0.0.1:8001'
const TERMINAL_STATUSES = new Set<RuntimeValidationStatus>(['completed', 'failed', 'partial', 'timed_out', 'cancelled'])
const MAX_POLL_FAILURES = 3

function statusTone(status?: RuntimeValidationStatus | RuntimeTestStatus) {
  if (status === 'completed' || status === 'Passed') return 'success' as const
  if (status === 'failed' || status === 'Failed' || status === 'timed_out') return 'danger' as const
  if (status === 'partial' || status === 'Skipped' || status === 'NotExecutable') return 'warning' as const
  return 'info' as const
}

function formatDuration(milliseconds?: number | null) {
  if (milliseconds == null) return '—'
  if (milliseconds < 1000) return `${Math.round(milliseconds)} ms`
  return `${(milliseconds / 1000).toFixed(2)} s`
}

function validateBaseUrl(value: string) {
  try {
    const url = new URL(value)
    return url.protocol === 'http:' || url.protocol === 'https:'
  } catch { return false }
}

export function RuntimeValidationPage() {
  const { id = '' } = useParams()
  const state = useAppState()
  const understandingRunId = state.artifacts.understanding?.run_id
  const project = state.projects.find((item) => item.id === id)
  const [baseUrl, setBaseUrl] = useState(DEFAULT_BASE_URL)
  const [run, setRun] = useState<RuntimeValidationRun | null>(null)
  const [report, setReport] = useState<RuntimeValidationReport | null>(null)
  const [starting, setStarting] = useState(false)
  const [polling, setPolling] = useState(false)
  const [pollFailures, setPollFailures] = useState(0)
  const [error, setError] = useState('')
  const timerRef = useRef<number | undefined>(undefined)

  useEffect(() => { if (id && state.activeProjectId !== id) state.setActiveProjectId(id) }, [id, state.activeProjectId, state.setActiveProjectId])
  useEffect(() => () => { if (timerRef.current !== undefined) window.clearTimeout(timerRef.current) }, [])

  const loadReport = useCallback(async (runId: string) => {
    try {
      const nextReport = await api.runtimeValidationReport(runId)
      setReport(nextReport)
    } catch (reason) {
      setError(reason instanceof Error ? `The run finished, but its report could not be loaded: ${reason.message}` : 'The runtime report could not be loaded.')
    }
  }, [])

  const pollRun = useCallback(async (runId: string) => {
    if (timerRef.current !== undefined) window.clearTimeout(timerRef.current)
    setPolling(true)
    try {
      const nextRun = await api.runtimeValidation(runId)
      setRun(nextRun)
      setPollFailures(0)
      setError('')
      if (TERMINAL_STATUSES.has(nextRun.status)) {
        setPolling(false)
        await loadReport(runId)
        return
      }
      timerRef.current = window.setTimeout(() => void pollRun(runId), 2000)
    } catch (reason) {
      setPollFailures((current) => {
        const next = current + 1
        if (next < MAX_POLL_FAILURES) timerRef.current = window.setTimeout(() => void pollRun(runId), 2000)
        else {
          setPolling(false)
          setError(reason instanceof Error ? `Status updates paused after ${MAX_POLL_FAILURES} attempts: ${reason.message}` : 'Status updates are temporarily unavailable.')
        }
        return next
      })
    }
  }, [loadReport])

  useEffect(() => {
    const runId = sessionStorage.getItem(`testforge-runtime-run:${id}`)
    if (runId) void pollRun(runId)
  }, [id, pollRun])

  const start = async () => {
    const normalizedUrl = baseUrl.trim().replace(/\/$/, '')
    if (!validateBaseUrl(normalizedUrl)) { setError('Enter a valid HTTP or HTTPS base URL.'); return }
    if (!understandingRunId) { setError('Code understanding must complete before runtime validation can run.'); return }
    setStarting(true); setError(''); setReport(null); setRun(null); setPollFailures(0)
    try {
      const nextRun = await api.startRuntimeValidation(id, understandingRunId, normalizedUrl)
      setRun(nextRun)
      if (TERMINAL_STATUSES.has(nextRun.status)) await loadReport(nextRun.run_id)
      else await pollRun(nextRun.run_id)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Runtime validation could not be started. Confirm that the target application is reachable and try again.')
    } finally { setStarting(false) }
  }

  const summary = report?.summary ?? run?.summary
  const busy = starting || polling
  const retryPolling = () => { if (run) { setError(''); setPollFailures(0); void pollRun(run.run_id) } }

  return <div className="page"><PageHeader title="Runtime Validation" subtitle={project ? `Execute generated tests against ${project.name} for ground-truth results.` : 'Execute generated tests against a running application.'} />
    <Section title="Target application" description="The target backend must be running and reachable from the TestForge backend.">
      <div className="runtime-launch-card">
        <label htmlFor="runtime-base-url">Base URL<input id="runtime-base-url" type="url" value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} disabled={busy} placeholder={DEFAULT_BASE_URL} /></label>
        <Button onClick={() => void start()} disabled={busy || !understandingRunId}>{starting ? <><RefreshCw className="spin" size={16} /> Starting…</> : <><Play size={16} /> Run Runtime Validation</>}</Button>
      </div>
      {!understandingRunId && !state.artifactsLoading && <ErrorNotice message="Runtime validation is locked until code understanding and quality optimization are available for this project." />}
      {error && <><ErrorNotice message={error} />{run && pollFailures >= MAX_POLL_FAILURES && <Button variant="secondary" onClick={retryPolling}><RefreshCw size={16} /> Retry status updates</Button>}</>}
    </Section>

    {busy && <section className="runtime-progress" aria-live="polite"><Loading label={starting ? 'Preparing runtime validation…' : `Runtime validation is ${run?.status ?? 'starting'}…`} />{run && <><div className="progress-track"><i style={{ width: run.status === 'pending' ? '25%' : '65%' }} /></div><small>Run {run.run_id} · status refreshes every 2 seconds</small></>}</section>}

    {run && !busy && <Section title="Validation summary" description={`Run ${run.run_id}`} action={<Badge tone={statusTone(run.status)}>{run.status.replaceAll('_', ' ')}</Badge>}>
      {summary ? <div className="runtime-metrics">
        <MetricCard icon={ShieldCheck} title="Pass rate" value={`${summary.pass_rate.toFixed(1)}%`} helper={`${summary.total} tests executed`} />
        <MetricCard icon={CheckCircle2} title="Passed" value={summary.passed} helper="Assertions satisfied" />
        <MetricCard icon={XCircle} title="Failed" value={summary.failed} helper="Assertions failed" />
        <MetricCard icon={SkipForward} title="Skipped" value={summary.skipped} helper="Skipped by pytest" />
        <MetricCard icon={TriangleAlert} title="Not executable" value={summary.not_executable} helper="Missing runtime inputs" />
        <MetricCard icon={Timer} title="Execution time" value={formatDuration(report?.duration_ms ?? run.duration_ms)} helper="Total wall-clock time" />
      </div> : <Empty title="No execution summary" detail={run.error_message || 'The run ended before results were produced.'} />}
      {run.error_message && <ErrorNotice message={run.error_message} />}
    </Section>}

    {report && <Section title="Individual test results" description="Ground-truth results captured by pytest.">
      <div className="table-card"><div className="table-scroll"><table><thead><tr><th>Test Case ID</th><th>Status</th><th>Duration</th><th>Failure / Skip reason</th></tr></thead><tbody>{report.results.map((result) => <tr key={result.test_case_id}><td><strong>{result.test_case_id}</strong></td><td><Badge tone={statusTone(result.runtime_status)}>{result.runtime_status}</Badge></td><td><span className="runtime-duration"><Clock3 size={14} />{formatDuration(result.execution_time_ms)}</span></td><td><span className="runtime-reason">{result.assertion_failure || result.logs || (result.runtime_status === 'Passed' ? 'Completed successfully.' : 'No reason was reported.')}</span></td></tr>)}</tbody></table></div></div>
      {!report.results.length && <Empty title="No individual results" detail="The runtime runner did not produce executable test results." />}
    </Section>}
  </div>
}
