import Badge from '@/components/ui/Badge'
import Panel from '@/components/ui/Panel'
import ProgressBar from '@/components/ui/ProgressBar'
import { getSignalLevel } from '@/utils/severity'

export default function SignalProbabilities({ signals, modelVersion }) {
  return (
    <Panel
      title="Signal Probabilities"
      right={<span className="font-mono text-caption tracking-wide font-medium text-muted">LIVE MODEL · {modelVersion}</span>}
    >
      <div className="space-y-5 p-3">
        {signals.map((signal) => {
          const isFaceMatch = signal.id === 'face' || signal.id === 'face_match'
          const level = (signal.level || getSignalLevel(signal.value)).toLowerCase()
          return (
            <div key={signal.id || signal.label} className="flex items-end gap-3">
              <div className="min-w-0 flex-1">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-body text-[#d8e0e8]">{isFaceMatch ? 'Live matches (24h)' : signal.label}</span>
                  <span className="font-mono text-body text-[#a5b1bf]">{isFaceMatch ? (signal.confirmed_24h || 0) : `${signal.value}%`}</span>
                </div>
                {!isFaceMatch && <ProgressBar value={signal.value} tone={level} />}
              </div>
              <Badge tone={level}>{level}</Badge>
            </div>
          )
        })}
      </div>
    </Panel>
  )
}