import clsx from 'clsx'
import { SEVERITY } from '@/utils/severity'

export default function ContributionRow({ label, value, tone, barWidth }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <span className={clsx('w-[150px] shrink-0 truncate text-caption', SEVERITY[tone]?.text)}>{label}</span>
      <div className="h-[5px] flex-1 bg-background"><span className={clsx('block h-full', SEVERITY[tone]?.bar)} style={{ width: `${barWidth}%` }} /></div>
      <span className="w-10 shrink-0 text-right font-mono text-caption text-[#d8e0e8]">{value}</span>
    </div>
  )
}