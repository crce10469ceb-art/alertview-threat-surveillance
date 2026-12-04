import clsx from 'clsx'

export default function CaseDetails({ details }) {
  return (
    <div className="grid grid-cols-1 border-t border-line px-3 py-2 sm:grid-cols-2 sm:gap-x-6">
      {details.map((detail, index) => (
        <div key={detail.label} className={clsx('flex min-w-0 items-center justify-between gap-3 border-b border-line py-2 last:border-b-0 sm:nth-[3]:border-b-0 sm:nth-[4]:border-b-0', index === 1 && 'sm:border-b')}>
          <span className="shrink-0 text-caption text-muted">{detail.label}</span>
          <span className={clsx('min-w-0 truncate text-right text-caption font-bold text-[#e0e6eb]', detail.mono && 'font-mono')}>{detail.value}</span>
        </div>
      ))}
    </div>
  )
}