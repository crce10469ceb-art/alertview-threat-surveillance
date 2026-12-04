import clsx from 'clsx'
import { Link } from 'react-router-dom'
import { STATUS } from '@/utils/status'

export default function ZoneCard({ zone }) {
  const styles = STATUS[zone.status]
  const alertWord = zone.alerts === 1 ? 'ALERT' : 'ALERTS'

  return (
    <Link
      to={`/zones/${encodeURIComponent(zone.id)}`}
      className={clsx(
        'flex h-[150px] flex-col justify-between border border-l-[3px] px-4 py-3 transition-colors hover:brightness-125 focus-visible:ring-2 focus-visible:ring-ok focus-visible:outline-none',
        styles.card,
      )}
    >
      <div className="flex items-start justify-between">
        <span className="font-mono text-body tracking-wide text-muted uppercase">
          {zone.zoneCode || zone.id}
        </span>
        <span className="font-mono text-micro text-muted">SCORE {Number(zone.score || 0).toFixed(2)}</span>
        <span
          className={clsx(
            'border px-2 py-0.5 font-mono text-micro leading-none font-medium tracking-wide',
            styles.badge,
          )}
        >
          {zone.alerts} {alertWord}
        </span>
      </div>

      <h2 className="text-title leading-none font-semibold text-[#f3f6f8]">
        {zone.name}
      </h2>

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <span className={clsx('size-[6px] rounded-full', styles.dot)} />
          <span
            className={clsx(
              'font-mono text-micro font-bold tracking-wide',
              styles.meta,
            )}
          >
            {styles.label}
          </span>
        </div>
        <span
          className={clsx(
            'font-mono text-micro tracking-wide',
            styles.meta,
          )}
        >
          UPDATED {zone.updatedAt}
        </span>
      </div>
    </Link>
  )
}
