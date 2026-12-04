import { Check, X } from 'lucide-react'
import Badge from '@/components/ui/Badge'
import Button from '@/components/ui/Button'
import { zones } from '@/data/zones'
import { formatTimeWindow } from '@/utils/feedbackStats'
import { getSignalLevel } from '@/utils/severity'

export const FEEDBACK_GRID_CLASSES = 'grid min-w-[900px] grid-cols-[32px_minmax(0,1fr)_150px_170px_auto]'
const LEVEL_TONES = { high: 'forecastHigh', medium: 'forecastMedium', low: 'forecastLow' }

export default function ReviewQueueRow({ prediction, index, decision, onDecision, onUndo }) {
  const zone = zones.find((item) => item.id === prediction.zoneId)
  const level = getSignalLevel(prediction.probability)
  const location = `Zone ${prediction.zoneId} — ${zone?.name ?? 'Unknown'}`
  const resolved = Boolean(decision)
  return <li className={`${FEEDBACK_GRID_CLASSES} min-h-[72px] items-center border-b border-line px-4 last:border-b-0 ${resolved ? 'opacity-60' : 'hover:bg-white/[0.035]'}`}><span className="font-mono text-micro text-[#4c6a99]">{String(index + 1).padStart(2, '0')}</span><div className="min-w-0"><p className="truncate text-body font-bold text-[#e0e6eb]">{location}</p><p className="mt-0.5 truncate text-caption text-muted">{prediction.incident}</p></div><span className="w-[145px]"><Badge tone={LEVEL_TONES[level]} block>{level}</Badge></span><div><p className="font-mono text-micro tracking-wide text-[#6f8fb8] uppercase">Time window</p><p className="mt-1 font-mono text-body font-bold text-[#e0e6eb]">{formatTimeWindow(prediction.windowStart, prediction.windowEnd)}</p></div><div className="flex justify-end gap-1.5">{resolved ? <div className="flex items-center gap-2"><span className={`flex items-center gap-1 text-caption ${decision === 'confirmed' ? 'text-ok' : 'text-muted'}`}>{decision === 'confirmed' ? <Check size={15} /> : <X size={15} />} {decision === 'confirmed' ? 'Confirmed' : 'Marked false alarm'}</span><Button variant="ghost" size="sm" onClick={() => onUndo(prediction.id)}>Undo</Button></div> : <><Button variant="solid-ok" size="sm" onClick={() => onDecision(prediction.id, 'confirmed')} aria-label={`Confirm prediction for ${location}`}>Confirmed</Button><Button variant="outline" size="sm" onClick={() => onDecision(prediction.id, 'rejected')} aria-label={`Mark prediction false alarm for ${location}`}>False Alarm</Button></>}</div></li>
}