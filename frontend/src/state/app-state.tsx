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
export interface PipelineJob {
  projectId: string
  projectName: string
  stage: string
  progress: number
  status: JobStatus
  error?: string
}

interface Activity { id: string; label: string; detail: string; at: Date }
interface AppState {
  projects: Project[]; setProjects: (value: Project[]) => void
  activeProjectId: string; setActiveProjectId: (value: string) => void
  artifacts: Artifacts; setArtifacts: (value: Artifacts | ((current: Artifacts) => Artifacts)) => void
  activities: Activity[]; record: (label: string, detail: string) => void
  uploadMode: UploadMode | null; openUpload: (mode: UploadMode) => void; closeUpload: () => void
  jobs: Record<string, PipelineJob>; startPipeline: (project: Project) => void
}

const Context = createContext<AppState | null>(null)

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([])
  const [activeProjectId, setActiveProjectIdState] = useState('')
  const [artifactsByProject, setArtifactsByProject] = useState<Record<string, Artifacts>>({})
  const [activities, setActivities] = useState<Activity[]>([])
  const [uploadMode, setUploadMode] = useState<UploadMode | null>(null)
  const [jobs, setJobs] = useState<Record<string, PipelineJob>>({})
  const artifacts = artifactsByProject[activeProjectId] ?? {}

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
      },
    }))
    record('Analysis started', project.name)

    void (async () => {
      try {
        updateJob(projectId, { stage: 'Analyzing dependencies', progress: 18 })
        const dependencyStart = await api.dependency(projectId)
        const dependency = await api.dependencyRun(dependencyStart.run_id)
        setProjectArtifacts(projectId, { dependency })

        updateJob(projectId, { stage: 'Understanding your code', progress: 36 })
        const understanding = await api.understand(projectId, dependency.run_id)
        setProjectArtifacts(projectId, { dependency, understanding })

        updateJob(projectId, { stage: 'Generating test cases', progress: 54 })
        const generation = await api.generate(projectId, understanding.run_id)
        setProjectArtifacts(projectId, { dependency, understanding, generation })

        updateJob(projectId, { stage: 'Verifying test coverage', progress: 70 })
        const verification = await api.verify(projectId, understanding.run_id, generation.generated_test_cases)
        setProjectArtifacts(projectId, { dependency, understanding, generation, verification })

        updateJob(projectId, { stage: 'Optimizing quality', progress: 84 })
        const quality = await api.optimize(projectId, understanding.run_id, generation.generated_test_cases, verification)

        updateJob(projectId, { stage: 'Saving final results', progress: 96 })
        const finalArtifacts: Artifacts = {
          dependency,
          understanding,
          generation: quality.test_generation,
          verification: quality.test_verification,
          quality,
        }
        setProjectArtifacts(projectId, finalArtifacts)
        updateJob(projectId, { stage: 'Analysis complete', progress: 100, status: 'complete' })
        record('Analysis completed', `${project.name} reached a quality score of ${quality.final_score}%`)
      } catch (reason) {
        const message = reason instanceof Error ? reason.message : 'Analysis could not be completed'
        updateJob(projectId, { stage: 'Analysis stopped', status: 'failed', error: message })
        record('Analysis failed', `${project.name}: ${message}`)
      }
    })()
  }

  useEffect(() => {
    if (!activeProjectId) return
    const projectId = activeProjectId
    let cancelled = false
    api.pipelineState(projectId).then((state) => {
      if (cancelled) return
      setProjectArtifacts(projectId, {
        dependency: state.dependency ?? undefined,
        understanding: state.understanding ?? undefined,
        generation: state.generation ?? undefined,
        verification: state.verification ?? undefined,
        quality: state.quality ?? undefined,
      })
    }).catch(() => undefined)
    return () => { cancelled = true }
  }, [activeProjectId])

  const value = useMemo(() => ({
    projects, setProjects, activeProjectId, setActiveProjectId, artifacts, setArtifacts,
    activities, record, uploadMode, openUpload: setUploadMode,
    closeUpload: () => setUploadMode(null), jobs, startPipeline,
  }), [projects, activeProjectId, artifacts, activities, uploadMode, jobs])
  return <Context.Provider value={value}>{children}</Context.Provider>
}

export function useAppState() {
  const state = useContext(Context)
  if (!state) throw new Error('AppStateProvider is missing')
  return state
}
