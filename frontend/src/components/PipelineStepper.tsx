import { Check, Clock3, LockKeyhole } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAppState } from '../state/app-state'

const stages = [
  ['Upload', '/projects'], ['Dependency', '/pipeline/dependencies'], ['Understanding', '/pipeline/understanding'],
  ['Generation', '/pipeline/generation'], ['Verification', '/pipeline/verification'], ['Coverage', '/pipeline/quality'], ['Runtime Validation', ''],
] as const

export function PipelineStepper() {
  const { pathname } = useLocation(); const navigate = useNavigate(); const { artifacts } = useAppState()
  const completed = [true, !!artifacts.dependency, !!artifacts.understanding, !!artifacts.generation, !!artifacts.verification, !!artifacts.quality]
  return <div className="stepper" aria-label="Pipeline progress">{stages.map(([label, path], index) => {
    const current = pathname === path; const done = completed[index]; const prerequisiteDone = index > 0 && completed[index - 1]; const disabled = index === 6 || (!current && !done && !prerequisiteDone)
    return <button key={label} disabled={disabled} onClick={() => path && navigate(path)} className={`step ${done ? 'complete' : current ? 'current' : 'pending'} ${disabled ? 'soon' : ''}`}>
      <span>{done ? <Check size={15} /> : disabled ? <LockKeyhole size={15} /> : <Clock3 size={15} />}</span><div><strong>{label}</strong><small>{disabled ? 'Coming Soon' : done ? 'Completed' : current ? 'Current' : 'Pending'}</small></div>
    </button>
  })}</div>
}
