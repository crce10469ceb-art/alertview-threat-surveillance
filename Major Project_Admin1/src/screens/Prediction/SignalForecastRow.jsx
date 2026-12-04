import Badge from '@/components/ui/Badge'
import ProgressBar from '@/components/ui/ProgressBar'
import { getSignalLevel } from '@/utils/severity'

const TONES = { high: 'forecastHigh', medium: 'forecastMedium', low: 'forecastLow' }

export default function SignalForecastRow({ signal, compare }) {
  const isFaceMatch = signal.id === 'face' || signal.id === 'face_match'
  const level = (signal.level || getSignalLevel(signal.value)).toLowerCase()
  const tone = TONES[level]
  if (isFaceMatch) {
    return (
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1"><span className="text-body font-semibold text-[#d8e0e8]">Live matches (24h)</span></div>
        <span className="font-mono text-body text-[#a5b1bf]">{signal.confirmed_24h || 0}</span>
        <span className="w-16 shrink-0"><Badge tone={tone}>{level}</Badge></span>
      </div>
    )
  }
  return (
    <div className="flex items-center gap-3">
      <div className="min-w-0 flex-1"><div className="mb-2 flex justify-between"><span className="text-body font-semibold text-[#d8e0e8]">{signal.label}</span><span className="font-mono text-body text-[#a5b1bf]">{signal.value}%</span></div><ProgressBar value={signal.value} ghostValue={compare ? signal.lastWeek : undefined} tone={tone} /></div>
      <span className="w-16 shrink-0"><Badge tone={tone}>{level}</Badge></span>
    </div>
  )
}