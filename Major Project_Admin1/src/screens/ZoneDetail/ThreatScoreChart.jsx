import Panel from '@/components/ui/Panel'

const Y_LABELS = ['1.0', '0.75', '0.50', '0.25', '0.0']
const X_LABELS = ['00:00', '06:00', '12:00', '18:00', 'NOW']

export default function ThreatScoreChart({ values }) {
  const points = values.map((value, index) => {
    const x = (index / (values.length - 1)) * 100
    const y = 100 - value * 100
    return `${x},${y}`
  }).join(' ')

  return (
    <Panel
      title="Threat Score — Last 24 Hours"
      right={
        <span className="flex items-center gap-1.5 font-mono text-caption tracking-wide font-medium text-muted">
          <span className="h-px w-4 bg-danger" /> LIVE SCORE
        </span>
      }
    >
      <div className="relative h-[204px] px-3 pt-3 pb-7">
        <div className="absolute top-3 bottom-7 left-8 right-3">
          <svg className="absolute inset-0 h-full w-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" aria-label="Threat score over the last 24 hours">
            {[0, 25, 50, 75, 100].map((position) => (
              <line key={`h-${position}`} x1="0" x2="100" y1={position} y2={position} stroke="#1a1f26" strokeWidth="0.7" vectorEffect="non-scaling-stroke" />
            ))}
            {[0, 25, 50, 75, 100].map((position) => (
              <line key={`v-${position}`} x1={position} x2={position} y1="0" y2="100" stroke="#141920" strokeWidth="0.7" vectorEffect="non-scaling-stroke" />
            ))}
            <line x1="0" x2="100" y1="30" y2="30" stroke="#ef4444" strokeDasharray="4 3" strokeWidth="0.8" vectorEffect="non-scaling-stroke" />
            <line x1="0" x2="100" y1="55" y2="55" stroke="#f59e0b" strokeDasharray="4 3" strokeWidth="0.8" vectorEffect="non-scaling-stroke" />
            <polyline points={points} fill="none" stroke="#ef4444" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
            <circle cx="100" cy={100 - values.at(-1) * 100} r="2.2" fill="#ef4444" stroke="#ef4444" strokeOpacity="0.25" strokeWidth="5" vectorEffect="non-scaling-stroke">
              <title>Current score: {values.at(-1).toFixed(2)}</title>
            </circle>
          </svg>
          <span className="absolute -top-3 right-0 font-mono text-micro text-danger">DANGER 0.70</span>
        </div>

        <div className="absolute top-3 bottom-7 left-0 flex flex-col justify-between font-mono text-micro text-muted">
          {Y_LABELS.map((label) => <span key={label}>{label}</span>)}
        </div>
        <div className="absolute right-3 bottom-2 left-8 flex justify-between font-mono text-micro text-muted">
          {X_LABELS.map((label) => <span key={label}>{label}</span>)}
        </div>
      </div>
    </Panel>
  )
}