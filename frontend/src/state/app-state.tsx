import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { DependencyRun, Project, QualityLoop, TestGeneration, UnderstandingResponse, VerificationResult } from '../api/types'

export interface Artifacts {
  dependency?: DependencyRun
  understanding?: UnderstandingResponse
  generation?: TestGeneration
  verification?: VerificationResult
  quality?: QualityLoop
}

export type UploadMode = 'zip' | 'github'
export type JobStatus = 'running' | 'complete' | 'failed'
export interface JobActivity {
  id: string
  label: string
  detail: string
  at: Date
  status: 'complete' | 'active' | 'failed'
}
export interface PipelineJob {
  projectId: string
  projectName: string
  stage: string
  progress: number
  status: JobStatus
  estimatedTime: string
  iteration: number
  timeline: JobActivity[]
  error?: string
}

interface Activity { id: string; label: string; detail: string; at: Date }
interface AppState {
  projects: Project[]; setProjects: (value: Project[]) => void
  refreshProjects: () => Promise<void>; removeProject: (id: string) => void
  activeProjectId: string; setActiveProjectId: (value: string) => void
  artifacts: Artifacts; setArtifacts: (value: Artifacts | ((current: Artifacts) => Artifacts)) => void
  artifactsLoading: boolean
  activities: Activity[]; record: (label: string, detail: string) => void
  uploadMode: UploadMode | null; openUpload: (mode: UploadMode) => void; closeUpload: () => void
  jobs: Record<string, PipelineJob>; startPipeline: (project: Project) => void
}

const Context = createContext<AppState | null>(null)

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([])
  const [activeProjectId, setActiveProjectIdState] = useState('')
  const [artifactsByProject, setArtifactsByProject] = useState<Record<string, Artifacts>>({})
  const [artifactsLoading, setArtifactsLoading] = useState(false)
  const [activities, setActivities] = useState<Activity[]>([])
  const [uploadMode, setUploadMode] = useState<UploadMode | null>(null)
  const [jobs, setJobs] = useState<Record<string, PipelineJob>>({})
  const artifacts = artifactsByProject[activeProjectId] ?? {}
  const refreshProjects = async () => {
    const response = await api.projects(0, 100)
    setProjects(response.items)
  }
  const removeProject = (id: string) => {
    setProjects(projects.filter((project) => project.id !== id))
    setArtifactsByProject((items) => {
      const next = { ...items }
      delete next[id]
      return next
    })
    if (activeProjectId === id) {
      setActiveProjectIdState('')
      sessionStorage.removeItem('activeProjectId')
    }
  }

  const setActiveProjectId = (value: string) => {
    setActiveProjectIdState(value)
    if (value) sessionStorage.setItem('activeProjectId', value)
    else sessionStorage.removeItem('activeProjectId')
  }
  const setArtifacts: AppState['setArtifacts'] = (value) => setArtifactsByProject((all) => {
    const current = all[activeProjectId] ?? {}
    return { ...all, [activeProjectId]: typeof value === 'function' ? value(current) : value }
  })
  const setProjectArtifacts = (projectId: string, value: Artifacts) => {
    setArtifactsByProject((all) => ({ ...all, [projectId]: value }))
  }
  const record = (label: string, detail: string) => setActivities((items) => [
    { id: crypto.randomUUID(), label, detail, at: new Date() },
    ...items,
  ].slice(0, 12))
  const updateJob = (projectId: string, update: Partial<PipelineJob>) => {
    setJobs((current) => ({
      ...current,
      [projectId]: { ...current[projectId], ...update },
    }))
  }
  const addJobActivity = (
    projectId: string,
    label: string,
    detail: string,
    status: JobActivity['status'] = 'complete',
  ) => {
    setJobs((current) => ({
      ...current,
      [projectId]: {
        ...current[projectId],
        timeline: [
          ...(current[projectId]?.timeline ?? []),
          { id: crypto.randomUUID(), label, detail, at: new Date(), status },
        ],
      },
    }))
  }

  const startPipeline = (project: Project) => {
    const projectId = project.id
    setActiveProjectId(projectId)
    setJobs((current) => ({
      ...current,
      [projectId]: {
        projectId,
        projectName: project.name,
        stage: 'Preparing analysis',
        progress: 8,
        status: 'running',
        estimatedTime: 'About 3–5 min',
        iteration: 0,
        timeline: [{
          id: crypto.randomUUID(),
          label: 'Project received',
          detail: 'Source is secure and ready for AI analysis.',
          at: new Date(),
          status: 'complete',
        }],
      },
    }))
    record('Analysis started', project.name)

    void (async () => {
      try {
        updateJob(projectId, { stage: 'Mapping your project structure', progress: 18 })
        const dependencyStart = await api.dependency(projectId)
        const dependency = await api.dependencyRun(dependencyStart.run_id)
        setProjectArtifacts(projectId, { dependency })
        addJobActivity(projectId, 'Project mapped', `${dependency.files.length} source files prepared for analysis.`)

        updateJob(projectId, { stage: 'Understanding architecture and behavior', progress: 36, estimatedTime: 'About 2–4 min' })
        const understanding = await api.understand(projectId, dependency.run_id)
        setProjectArtifacts(projectId, { dependency, understanding })
        addJobActivity(projectId, 'Code intelligence ready', understanding.result?.project_summary ?? 'Architecture and behavior were analyzed.')

        updateJob(projectId, { stage: 'Designing high-value test scenarios', progress: 54, estimatedTime: 'About 2 min' })
        const generation = await api.generate(projectId, understanding.run_id)
        setProjectArtifacts(projectId, { dependency, understanding, generation })
        addJobActivity(projectId, 'Test suite drafted', `${generation.total_after_deduplication} unique test cases generated.`)

        updateJob(projectId, { stage: 'Validating tests against your code', progress: 70, estimatedTime: 'About 1–2 min' })
        const verification = await api.verify(projectId, understanding.run_id, generation.generated_test_cases)
        setProjectArtifacts(projectId, { dependency, understanding, generation, verification })
        addJobActivity(projectId, 'Evidence checked', `${verification.summary.verified} tests verified against source evidence.`)

        updateJob(projectId, { stage: 'Improving weak coverage automatically', progress: 84, estimatedTime: 'Under a minute', iteration: 1 })
        let quality = await api.optimize(projectId, understanding.run_id, generation.generated_test_cases, verification)
        for (let resumeAttempt = 1; quality.processing_status === 'partial_success' && resumeAttempt <= 2; resumeAttempt += 1) {
          setProjectArtifacts(projectId, { dependency, understanding, generation: quality.test_generation, verification: quality.test_verification, quality })
          updateJob(projectId, { stage: 'Waiting for AI capacity', status: 'running', estimatedTime: 'Resuming automatically', iteration: quality.iterations })
          addJobActivity(projectId, 'Optimization paused', `Providers are cooling down. Resume attempt ${resumeAttempt} will start automatically.`)
          await new Promise(resolve => window.setTimeout(resolve, 5000))
          quality = await api.optimize(projectId, understanding.run_id, quality.test_generation.generated_test_cases, quality.test_verification)
        }
        addJobActivity(projectId, 'Quality target evaluated', `${quality.iterations} optimization iteration${quality.iterations === 1 ? '' : 's'} completed.`)

        updateJob(projectId, { stage: 'Preparing your final workspace', progress: 96, estimatedTime: 'A few seconds', iteration: quality.iterations })
        const finalArtifacts: Artifacts = {
          dependency,
          understanding,
          generation: quality.test_generation,
          verification: quality.test_verification,
          quality,
        }
        setProjectArtifacts(projectId, finalArtifacts)
        addJobActivity(projectId, 'Workspace ready', `Final quality score: ${quality.final_score}%.`)
        updateJob(projectId, { stage: 'Analysis complete', progress: 100, status: 'complete', estimatedTime: 'Complete' })
        record('Analysis completed', `${project.name} reached a quality score of ${quality.final_score}%`)
      } catch (reason) {
        const message = reason instanceof Error ? reason.message : 'Analysis could not be completed'
        addJobActivity(projectId, 'Analysis paused', message, 'failed')
        updateJob(projectId, { stage: 'Analysis stopped', status: 'failed', error: message })
        record('Analysis failed', `${project.name}: ${message}`)
      }
    })()
  }

  useEffect(() => {
    if (!activeProjectId) return
    const projectId = activeProjectId
    let cancelled = false
    setArtifactsLoading(true)
    let timer: number | undefined
    const poll = () => api.pipelineState(projectId).then((state) => {
      if (cancelled) return
      setProjectArtifacts(projectId, {
        dependency: state.dependency ?? undefined,
        understanding: state.understanding ?? undefined,
        generation: state.generation ?? undefined,
        verification: state.verification ?? undefined,
        quality: state.quality ?? undefined,
      })
      if (state.quality?.processing_status === 'in_progress' || state.quality?.processing_status === 'partial_success') {
        timer = window.setTimeout(poll, 3000)
      }
    }).catch(() => {
      if (!cancelled) timer = window.setTimeout(poll, 5000)
    }).finally(() => { if (!cancelled) setArtifactsLoading(false) })
    void poll()
    return () => { cancelled = true; if (timer !== undefined) window.clearTimeout(timer) }
  }, [activeProjectId])

  const value = useMemo(() => ({
    projects, setProjects, refreshProjects, removeProject, activeProjectId, setActiveProjectId, artifacts, setArtifacts, artifactsLoading,
    activities, record, uploadMode, openUpload: setUploadMode,
    closeUpload: () => setUploadMode(null), jobs, startPipeline,
  }), [projects, activeProjectId, artifacts, artifactsLoading, activities, uploadMode, jobs])
  return <Context.Provider value={value}>{children}</Context.Provider>
}

export function useAppState() {
  const state = useContext(Context)
  if (!state) throw new Error('AppStateProvider is missing')
  return state
}
