import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import type { DependencyRun, Project, QualityLoop, TestGeneration, UnderstandingResponse, VerificationResult } from '../api/types'
import { api } from '../api/client'

interface Artifacts {
  dependency?: DependencyRun
  understanding?: UnderstandingResponse
  generation?: TestGeneration
  verification?: VerificationResult
  quality?: QualityLoop
}
interface Activity { id: string; label: string; detail: string; at: Date }
interface AppState {
  projects: Project[]; setProjects: (value: Project[]) => void
  activeProjectId: string; setActiveProjectId: (value: string) => void
  artifacts: Artifacts; setArtifacts: (value: Artifacts | ((current: Artifacts) => Artifacts)) => void
  activities: Activity[]; record: (label: string, detail: string) => void
  uploadOpen: boolean; setUploadOpen: (value: boolean) => void
}

const Context = createContext<AppState | null>(null)

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([])
  const [activeProjectId, setActiveProjectIdState] = useState(() => sessionStorage.getItem('activeProjectId') ?? '')
  const [artifactsByProject, setArtifactsByProject] = useState<Record<string, Artifacts>>({})
  const [activities, setActivities] = useState<Activity[]>([])
  const [uploadOpen, setUploadOpen] = useState(false)
  const artifacts = artifactsByProject[activeProjectId] ?? {}
  const setActiveProjectId = (value: string) => { setActiveProjectIdState(value); sessionStorage.setItem('activeProjectId', value) }
  const setArtifacts: AppState['setArtifacts'] = (value) => setArtifactsByProject((all) => {
    const current = all[activeProjectId] ?? {}
    return { ...all, [activeProjectId]: typeof value === 'function' ? value(current) : value }
  })
  const record = (label: string, detail: string) => setActivities((items) => [{ id: crypto.randomUUID(), label, detail, at: new Date() }, ...items].slice(0, 8))
  useEffect(() => { if (!activeProjectId && projects[0]) setActiveProjectId(projects[0].id) }, [projects, activeProjectId])
  useEffect(() => {
    if (!activeProjectId) return
    const projectId = activeProjectId
    let cancelled = false
    api.pipelineState(projectId).then((state) => {
      if (cancelled) return
      setArtifactsByProject((all) => ({
        ...all,
        [projectId]: {
          dependency: state.dependency ?? undefined,
          understanding: state.understanding ?? undefined,
          generation: state.generation ?? undefined,
          verification: state.verification ?? undefined,
          quality: state.quality ?? undefined,
        },
      }))
    }).catch(() => {
      if (!cancelled) {
        setArtifactsByProject((all) => ({ ...all, [projectId]: {} }))
      }
    })
    return () => { cancelled = true }
  }, [activeProjectId])
  const value = useMemo(() => ({ projects, setProjects, activeProjectId, setActiveProjectId, artifacts, setArtifacts, activities, record, uploadOpen, setUploadOpen }), [projects, activeProjectId, artifacts, activities, uploadOpen])
  return <Context.Provider value={value}>{children}</Context.Provider>
}

export function useAppState() {
  const state = useContext(Context)
  if (!state) throw new Error('AppStateProvider is missing')
  return state
}
