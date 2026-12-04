import clsx from 'clsx'
import ProgressBar from '@/components/ui/ProgressBar'
import CaptureFrame from './CaptureFrame'

export default function MatchComparison({ liveCapture, matchScore, confidenceLabel, subjectLabel, subjectValue, details, camera }) {
  return (
    <div className="grid grid-cols-1 items-start gap-4 p-4 lg:grid-cols-2">
      <CaptureFrame capture={liveCapture} alt={`Live capture from ${camera}`} />

      <div className="flex min-w-0 flex-col border border-line bg-[#0b0e12]">
        <div className="px-4 py-3.5">
          <p className="font-mono text-micro tracking-wide font-medium text-muted uppercase">{confidenceLabel}</p>
          <p className="mt-1.5 font-mono text-display leading-none font-medium text-ok">{matchScore}%</p>
          <div className="mt-3">
            <ProgressBar value={matchScore} tone="ok" height={6} />
          </div>
          <p className="mt-3 font-mono text-caption text-muted">
            {subjectLabel} <span className="font-bold text-[#e0e6eb]">{subjectValue || 'Unmatched'}</span>
          </p>
        </div>

        <dl className="border-t border-line">
          {details.map((detail) => (
            <div key={detail.label} className="flex items-baseline justify-between gap-3 border-b border-line px-4 py-2 last:border-b-0">
              <dt className="shrink-0 text-caption text-muted">{detail.label}</dt>
              <dd className={clsx('min-w-0 truncate text-right text-caption font-bold text-[#e0e6eb]', detail.mono && 'font-mono')}>{detail.value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  )
}
