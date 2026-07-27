import { useState, type FormEvent } from 'react'
import { GitBranch, Upload, X } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAppState } from '../state/app-state'
import { Button, ErrorNotice } from './ui'

export function UploadModal() {
  const state = useAppState()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const mode = state.uploadMode
  if (!mode) return null

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = new FormData(event.currentTarget)
      const project = mode === 'zip'
        ? await api.upload(data)
        : await api.github({
            name: String(data.get('name')),
            description: String(data.get('description') ?? ''),
            github_url: String(data.get('github_url')),
          })
      state.setProjects([project, ...state.projects.filter((item) => item.id !== project.id)])
      state.closeUpload()
      state.startSecurityScan(project)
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
        <div><h2 id="upload-title">{isZip ? 'Upload a ZIP project' : 'Import from GitHub'}</h2><p>We’ll run a security scan first. You can review the report before starting test generation.</p></div>
        <button className="icon-button" aria-label="Close dialog" onClick={state.closeUpload}><X size={18} /></button>
      </div>
      <form onSubmit={submit} className="form-stack">
        <label>Project name<input name="name" required placeholder="Customer API" /></label>
        <label>Description<textarea name="description" rows={3} placeholder="Optional project context" /></label>
        {isZip
          ? <label>ZIP archive<input name="uploaded_file" type="file" accept=".zip" required /></label>
          : <label>Public repository URL<input name="github_url" type="url" required placeholder="https://github.com/org/repository" /></label>}
        {error && <ErrorNotice message={error} />}
        <div className="modal-actions"><Button type="button" variant="secondary" onClick={state.closeUpload}>Cancel</Button><Button disabled={busy}>{busy ? 'Adding project…' : isZip ? 'Upload and scan' : 'Import and scan'}</Button></div>
      </form>
    </div>
  </div>
}
