import { useState, type FormEvent } from 'react'
import { GitBranch, Upload, X } from 'lucide-react'
import { api } from '../api/client'
import { useAppState } from '../state/app-state'
import { Button, ErrorNotice } from './ui'

export function UploadModal() {
  const { uploadOpen, setUploadOpen, projects, setProjects, setActiveProjectId, record } = useAppState()
  const [tab, setTab] = useState<'zip' | 'github'>('zip'); const [busy, setBusy] = useState(false); const [error, setError] = useState('')
  if (!uploadOpen) return null
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const data = new FormData(event.currentTarget)
      const project = tab === 'zip' ? await api.upload(data) : await api.github({ name: String(data.get('name')), description: String(data.get('description') ?? ''), github_url: String(data.get('github_url')) })
      setProjects([project, ...projects.filter((item) => item.id !== project.id)]); setActiveProjectId(project.id); record('Project uploaded', project.name); setUploadOpen(false)
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Upload failed') } finally { setBusy(false) }
  }
  return <div className="modal-backdrop" role="presentation" onMouseDown={() => setUploadOpen(false)}><div className="modal" role="dialog" aria-modal="true" onMouseDown={(e) => e.stopPropagation()}>
    <div className="modal-head"><div><h2>Upload project</h2><p>Add source code for analysis.</p></div><button className="icon-button" onClick={() => setUploadOpen(false)}><X size={18} /></button></div>
    <div className="tabs"><button type="button" className={tab === 'zip' ? 'active' : ''} onClick={() => setTab('zip')}><Upload size={16} /> ZIP archive</button><button type="button" className={tab === 'github' ? 'active' : ''} onClick={() => setTab('github')}><GitBranch size={16} /> GitHub</button></div>
    <form onSubmit={submit} className="form-stack"><label>Project name<input name="name" required placeholder="Customer API" /></label><label>Description<textarea name="description" rows={3} placeholder="Optional project context" /></label>{tab === 'zip' ? <label>Source archive<input name="uploaded_file" type="file" accept=".zip" required /></label> : <label>Repository URL<input name="github_url" type="url" required placeholder="https://github.com/org/repository" /></label>}{error && <ErrorNotice message={error} />}<div className="modal-actions"><Button type="button" variant="secondary" onClick={() => setUploadOpen(false)}>Cancel</Button><Button disabled={busy}>{busy ? 'Uploading…' : 'Upload project'}</Button></div></form>
  </div></div>
}
