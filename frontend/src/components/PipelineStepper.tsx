import { Check, Clock3, LockKeyhole } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAppState } from '../state/app-state'

const stages = [
  ['Upload', '/projects'], ['Dependency', '/pipeline/dependencies'], ['Understanding', '/pipeline/understanding'],
  ['Generation', '/pipeline/generation'], ['Verification', '/pipeline/verification'], ['Coverage', '/pipeline/quality'], ['Runtime Validation', '/runtime-validation'],
] as const

export function PipelineStepper() {
  const { pathname } = useLocation(); const navigate = useNavigate(); const { activeProjectId, artifacts } = useAppState()
  const completed = [true, !!artifacts.dependency, !!artifacts.understanding, !!artifacts.generation, !!artifacts.verification, !!artifacts.quality, false]
  return <div className="stepper" aria-label="Pipeline progress">{stages.map(([label, path], index) => {
    const target = index === 6 ? `${path}/${activeProjectId}` : path
    const current = index === 6 ? pathname.startsWith('/runtime-validation/') : pathname === path; const done = completed[index]; const prerequisiteDone = index > 0 && completed[index - 1]; const disabled = !activeProjectId || (!current && !done && !prerequisiteDone)
    return <button key={label} disabled={disabled} onClick={() => target && navigate(target)} className={`step ${done ? 'complete' : current ? 'current' : 'pending'} ${disabled ? 'soon' : ''}`}>
      <span>{done ? <Check size={15} /> : disabled ? <LockKeyhole size={15} /> : <Clock3 size={15} />}</span><div><strong>{label}</strong><small>{disabled ? 'Locked' : done ? 'Completed' : current ? 'Current' : 'Available'}</small></div>
    </button>
  })}</div>
}
