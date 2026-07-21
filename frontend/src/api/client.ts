import type { DependencyResponse, DependencyRun, Project, ProjectList, QualityLoop, TestGeneration, UnderstandingResponse, VerificationResult } from './types'

const API_BASE = import.meta.env.VITE_API_URL ?? '/api'

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init)
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try { const body = await response.json(); message = body.detail ?? message } catch { /* empty */ }
    throw new ApiError(response.status, typeof message === 'string' ? message : JSON.stringify(message))
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

const json = (body: unknown): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  health: () => request<Record<string, string>>('/health'),
  projects: (skip = 0, limit = 10) => request<ProjectList>(`/projects?skip=${skip}&limit=${limit}`),
  project: (id: string) => request<Project>(`/projects/${id}`),
  upload: (form: FormData) => request<Project>('/projects/upload', { method: 'POST', body: form }),
  github: (body: { name: string; description?: string; github_url: string }) => request<Project>('/projects/github', json(body)),
  deleteProject: (id: string) => request<void>(`/projects/${id}`, { method: 'DELETE' }),
  dependency: (projectId: string) => request<DependencyResponse>(`/projects/${projectId}/dependencies`, { method: 'POST' }),
  dependencyRun: (runId: string) => request<DependencyRun>(`/dependency-runs/${runId}`),
  understand: (projectId: string, runId: string) => request<UnderstandingResponse>(`/projects/${projectId}/understand`, json({ dependency_run_id: runId })),
  generate: (projectId: string, runId: string) => request<TestGeneration>(`/projects/${projectId}/generate-test-cases`, json({ code_understanding_run_id: runId })),
  verify: (projectId: string, runId: string, tests: TestGeneration['generated_test_cases']) => request<VerificationResult>(`/projects/${projectId}/verify-test-cases`, json({ code_understanding_run_id: runId, test_cases: tests })),
  optimize: (projectId: string, runId: string, tests: TestGeneration['generated_test_cases'], verification: VerificationResult) => request<QualityLoop>(`/projects/${projectId}/optimize-test-quality`, json({ code_understanding_run_id: runId, test_cases: tests, verification })),
}
