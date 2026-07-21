import { AlertCircle, LoaderCircle, type LucideIcon } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

export function Button({ variant = 'primary', className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger' }) {
  return <button className={`button button-${variant} ${className}`} {...props} />
}
export function PageHeader({ title, subtitle, action }: { title: string; subtitle: string; action?: ReactNode }) {
  return <div className="page-header"><div><h1>{title}</h1><p>{subtitle}</p></div>{action}</div>
}
export function MetricCard({ icon: Icon, title, value, helper }: { icon: LucideIcon; title: string; value: ReactNode; helper: string }) {
  return <article className="metric-card"><span className="icon-box"><Icon size={18} /></span><span className="metric-title">{title}</span><strong>{value}</strong><small>{helper}</small></article>
}
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'success' | 'info' | 'warning' | 'danger' | 'neutral' }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}
export function Loading({ label = 'Loading…' }: { label?: string }) { return <div className="state"><LoaderCircle className="spin" size={22} /><p>{label}</p></div> }
export function Empty({ title, detail, action }: { title: string; detail: string; action?: ReactNode }) { return <div className="state"><h3>{title}</h3><p>{detail}</p>{action}</div> }
export function ErrorNotice({ message }: { message: string }) { return <div className="error-notice"><AlertCircle size={18} /><span>{message}</span></div> }
export function Section({ title, description, children, action }: { title: string; description?: string; children: ReactNode; action?: ReactNode }) {
  return <section className="section"><div className="section-head"><div><h2>{title}</h2>{description && <p>{description}</p>}</div>{action}</div>{children}</section>
}
