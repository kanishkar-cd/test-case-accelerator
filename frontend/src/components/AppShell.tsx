import { useEffect, useState } from 'react'
import { BarChart3, Bell, Box, Braces, ChevronDown, CircleUserRound, Code2, Download, FileCheck2, FolderKanban, Gauge, LayoutDashboard, Menu, Moon, Search, Settings, ShieldCheck, Sun, Upload, X } from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAppState } from '../state/app-state'
import { Button } from './ui'; import { UploadModal } from './UploadModal'

const nav = [
  ['Overview', '/', LayoutDashboard], ['Projects', '/projects', FolderKanban], ['Pipeline', '/pipeline/dependencies', Gauge],
  ['Dependency Analysis', '/pipeline/dependencies', Box, true], ['Code Understanding', '/pipeline/understanding', Code2, true], ['Test Generation', '/pipeline/generation', Braces, true],
  ['Test Verification', '/pipeline/verification', FileCheck2, true], ['Coverage & Quality', '/pipeline/quality', BarChart3, true], ['Export', '/export', Download], ['Settings', '/settings', Settings],
] as const
export function AppShell() {
  const state = useAppState(); const navigate = useNavigate(); const [mobile, setMobile] = useState(false); const [dark, setDark] = useState(false)
  useEffect(() => { api.projects(0, 100).then((r) => state.setProjects(r.items)).catch(() => undefined) }, [])
  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light' }, [dark])
  return <div className="app-shell"><aside className={mobile ? 'sidebar open' : 'sidebar'}><div className="brand"><span><Braces size={19} /></span><strong>TestForge</strong><button onClick={() => setMobile(false)}><X size={18} /></button></div><nav>{nav.map(([label, to, Icon, nested]) => <NavLink end={to === '/'} key={label} to={to} className={({ isActive }) => `${nested ? 'nested ' : ''}${isActive ? 'active' : ''}`}><Icon size={18} /><span>{label}</span></NavLink>)}<div className="disabled-nav"><ShieldCheck size={18} /><span>Runtime Validation</span><em>Coming Soon</em></div></nav></aside>
    <div className="app-body"><header className="topbar"><button className="mobile-menu" onClick={() => setMobile(true)}><Menu size={20} /></button><button className="project-select" onClick={() => navigate('/projects')}><span>{state.projects.find((p) => p.id === state.activeProjectId)?.name ?? 'Select project'}</span><ChevronDown size={16} /></button><div className="global-search"><Search size={18} /><input aria-label="Global search" placeholder="Search projects…" /></div><button className="icon-button" onClick={() => setDark(!dark)}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button><button className="icon-button"><Bell size={18} /></button><CircleUserRound size={30} className="profile" /><Button onClick={() => state.setUploadOpen(true)}><Upload size={17} /> Upload project</Button></header><main><Outlet /></main></div><UploadModal />
  </div>
}
