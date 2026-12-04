import clsx from 'clsx'
import { SEVERITY } from '@/utils/severity'

export default function ProgressBar({ value, tone, ghostValue, height = 5 }) {
  const styles = SEVERITY[tone] ?? SEVERITY.ok
  return (
    <div className="relative w-full bg-background" style={{ height }}>
      {ghostValue !== undefined && <span className="absolute inset-y-0 left-0 bg-white/15" style={{ width: `${ghostValue}%` }} />}
      <span className={clsx('absolute inset-y-0 left-0', styles.bar)} style={{ width: `${value}%` }} />
    </div>
  )
}