import { useEffect, useState } from 'react'
import { BarChart3, Braces, ChevronDown, CircleUserRound, Clock3, FileCheck2, FolderKanban, LayoutDashboard, Menu, Moon, PanelLeftClose, PanelLeftOpen, Settings, Sun, X } from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAppState } from '../state/app-state'
import { UploadModal } from './UploadModal'

const nav = [
  ['Dashboard', '/', LayoutDashboard],
  ['Projects', '/projects', FolderKanban],
  ['Test Cases', '/test-cases', FileCheck2],
  ['Reports', '/reports', BarChart3],
  ['History', '/history', Clock3],
  ['Settings', '/settings', Settings],
] as const

export function AppShell() {
  const state = useAppState()
  const navigate = useNavigate()
  const [mobile, setMobile] = useState(false)
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('sidebarCollapsed') === 'true')
  const [dark, setDark] = useState(() => localStorage.getItem('theme') === 'dark')
  useEffect(() => { api.projects(0, 100).then((response) => state.setProjects(response.items)).catch(() => undefined) }, [])
  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light'; localStorage.setItem('theme', dark ? 'dark' : 'light') }, [dark])
  const toggleCollapsed = () => { setCollapsed((value) => { localStorage.setItem('sidebarCollapsed', String(!value)); return !value }) }

  return <div className={`app-shell ${collapsed ? 'sidebar-collapsed' : ''}`}>
    <aside className={`sidebar ${mobile ? 'open' : ''}`}>
      <div className="brand"><span><Braces size={19} /></span><strong>TestForge</strong><button className="mobile-close" aria-label="Close navigation" onClick={() => setMobile(false)}><X size={18} /></button></div>
      <nav aria-label="Primary navigation">{nav.map(([label, to, Icon]) => <NavLink end={to === '/'} key={label} to={to} title={collapsed ? label : undefined} onClick={() => setMobile(false)} className={({ isActive }) => isActive ? 'active' : ''}><Icon size={19} /><span>{label}</span></NavLink>)}</nav>
      <button className="collapse-control" onClick={toggleCollapsed} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>{collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}<span>Collapse</span></button>
    </aside>
    {mobile && <button className="sidebar-scrim" aria-label="Close navigation" onClick={() => setMobile(false)} />}
    <div className="app-body">
      <header className="topbar">
        <button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobile(true)}><Menu size={20} /></button>
        <button className="project-select" onClick={() => navigate('/projects')}><span>{state.projects.find((project) => project.id === state.activeProjectId)?.name ?? 'Choose a project'}</span><ChevronDown size={16} /></button>
        <div className="topbar-spacer" />
        <button className="icon-button" aria-label="Toggle color theme" onClick={() => setDark(!dark)}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
        <CircleUserRound size={30} className="profile" aria-label="User profile" />
      </header>
      <main><Outlet /></main>
    </div>
    <UploadModal />
  </div>
}
