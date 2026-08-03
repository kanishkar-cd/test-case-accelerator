import { useState, type FormEvent } from 'react'
import { GitBranch, Upload, X } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAppState, type WorkflowMode } from '../state/app-state'
import { Button, ErrorNotice } from './ui'

export function UploadModal() {
  const state = useAppState()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [workflowMode, setWorkflowMode] = useState<WorkflowMode>('quick')
  const mode = state.uploadMode
  if (!mode) return null

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = new FormData(event.currentTarget)
      const githubRequest = {
        name: String(data.get('name')),
        description: String(data.get('description') ?? ''),
        github_url: String(data.get('github_url')),
      }
      const workflow = workflowMode === 'quick'
        ? mode === 'zip' ? await api.upload(data) : await api.github(githubRequest)
        : await (async () => {
            const project = mode === 'zip' ? await api.uploadProject(data) : await api.githubProject(githubRequest)
            return api.workflowState(project.id)
          })()
      const project = workflow.project
      state.setProjects([project, ...state.projects.filter((item) => item.id !== project.id)])
      state.closeUpload()
      state.beginApprovalWorkflow(workflow, workflowMode)
      navigate(`/processing/${project.id}`)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Project could not be added')
    } finally {
      setBusy(false)
    }
  }

  const isZip = mode === 'zip'
  return <div className="modal-backdrop" role="presentation" onMouseDown={state.closeUpload}>
    <div className="modal" role="dialog" aria-modal="true" aria-labelledby="upload-title" onMouseDown={(event) => event.stopPropagation()}>
      <div className="modal-head">
        <div className="modal-title-icon">{isZip ? <Upload size={20} /> : <GitBranch size={20} />}</div>
        <div><h2 id="upload-title">{isZip ? 'Upload a ZIP project' : 'Import from GitHub'}</h2><p>Choose automatic execution or review every stage before it continues.</p></div>
        <button className="icon-button" aria-label="Close dialog" onClick={state.closeUpload}><X size={18} /></button>
      </div>
      <form onSubmit={submit} className="form-stack">
        <label>Project name<input name="name" required placeholder="Customer API" /></label>
        <label>Description<textarea name="description" rows={3} placeholder="Optional project context" /></label>
        <fieldset className="workflow-mode-selector"><legend>Workflow mode</legend><label><input type="radio" name="workflow_mode" value="quick" checked={workflowMode === 'quick'} onChange={() => setWorkflowMode('quick')} /><span><strong>Quick Mode</strong><small>Runs automatically, pausing after generated tests and runtime validation.</small></span></label><label><input type="radio" name="workflow_mode" value="review" checked={workflowMode === 'review'} onChange={() => setWorkflowMode('review')} /><span><strong>Review Mode</strong><small>Requires approval before each stage continues.</small></span></label></fieldset>
        {isZip
          ? <label>ZIP archive<input name="uploaded_file" type="file" accept=".zip" required /></label>
          : <label>Public repository URL<input name="github_url" type="url" required placeholder="https://github.com/org/repository" /></label>}
        {error && <ErrorNotice message={error} />}
        <div className="modal-actions"><Button type="button" variant="secondary" onClick={state.closeUpload}>Cancel</Button><Button disabled={busy}>{busy ? 'Adding project…' : isZip ? 'Upload and scan' : 'Import and scan'}</Button></div>
      </form>
    </div>
  </div>
}
