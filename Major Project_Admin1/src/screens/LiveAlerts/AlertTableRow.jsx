import { Link } from 'react-router-dom'
import Badge from '@/components/ui/Badge'
import Thumbnail from '@/components/ui/Thumbnail'
import ConfidenceBar from './ConfidenceBar'
import { formatIST } from '@/utils/time'

export const ALERT_GRID_CLASSES = 'grid min-w-[1150px] grid-cols-[215px_130px_150px_200px_150px_150px_110px_minmax(100px,1fr)]'

export default function AlertTableRow({ alert }) {
  const isDanger = alert.severity === 'danger'
  const alertType = alert.type || ''
  const faces = alert.raw_signals?.faces || []
  const weapons = alert.raw_signals?.weapons || []
  const behavior = alert.raw_signals?.behavior
  const identity = faces.find((face) => face?.name)

  // Keep the sub-label consistent with the incident type: a weapon alert
  // describes the weapon, not a face that happened to be in the same frame.
  let subtitle = null
  let subtitleTone = 'text-muted'
  if (alertType === 'Face Match') {
    const identityName = identity ? `${identity.name}${identity.is_watchlist ? ' · watchlist' : ''}` : null
    subtitle = identityName
    subtitleTone = 'text-ok'
  } else if (alertType.includes('Weapon')) {
    const weapon = weapons[0]
    if (weapon) {
      const confidence = weapon.confidence == null ? null : `${Math.round(Number(weapon.confidence) * 100)}%`
      subtitle = [weapon.class || 'weapon', confidence].filter(Boolean).join(' · ')
    }
  } else if (alertType.includes('Violence') && behavior?.label) {
    const confidence = behavior.confidence == null ? null : `${Math.round(Number(behavior.confidence) * 100)}%`
    subtitle = [behavior.label, confidence].filter(Boolean).join(' · ')
  }

  const destination = alert.status === 'pending'
    ? `/review/${alert.id}`
    : `/zones/${alert.zoneId}`
  const cellClass = 'flex min-w-0 items-center px-2.5'

  return (
    <Link
      to={destination}
      role="row"
      className={`${ALERT_GRID_CLASSES} h-14 border-b border-line border-l-[3px] transition-colors hover:bg-white/[0.035] focus-visible:relative focus-visible:z-10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ok ${isDanger ? 'border-l-danger bg-danger/[0.08]' : 'border-l-transparent'}`}
    >
      <span role="cell" className={`${cellClass} font-mono text-body font-bold text-[#f5e7b2]`}>{formatIST(alert.timestamp)}</span>
      <span role="cell" className={`${cellClass} text-body font-semibold text-[#e0e6eb]`}>{alert.zoneCode || alert.zoneId}</span>
      <span role="cell" className={`${cellClass} font-mono text-body font-bold text-[#e0e6eb]`}>{alert.camera}</span>
      <span role="cell" className={`${cellClass} gap-2 text-body text-[#e0e6eb]`}>
        <span className="flex size-6 shrink-0 items-center justify-center border border-line bg-[#151b21] font-mono text-micro text-muted">{alert.type[0]}</span>
        <span className="flex min-w-0 flex-col leading-tight">
          <span className="truncate">{alert.type}</span>
          {subtitle && <span className={`truncate font-mono text-micro ${subtitleTone}`}>{subtitle}</span>}
        </span>
      </span>
      <span role="cell" className={cellClass}><Badge tone={alert.severity}>{alert.severity}</Badge></span>
      <span role="cell" className={cellClass}><ConfidenceBar value={alert.confidence} /></span>
      <span role="cell" className={cellClass}><Thumbnail src={alert.thumbnail} size="h-6 w-[30px]" /></span>
      <span role="cell" className={cellClass}><Badge tone={alert.status === 'pending' ? 'info' : 'observe'}>{alert.source === 'camera_event' ? 'CAMERA · ' : ''}{alert.status}</Badge></span>
    </Link>
  )
}