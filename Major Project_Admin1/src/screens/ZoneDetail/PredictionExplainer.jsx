import { Info } from 'lucide-react'
import { useState } from 'react'
import Panel from '@/components/ui/Panel'

export default function PredictionExplainer({ contributions, summary, alertsCounted = [] }) {
  const [expanded, setExpanded] = useState(true)

  return (
    <Panel
      title={
        <span className="flex items-center gap-2 normal-case tracking-normal">
          <span className="flex size-5 items-center justify-center border border-ok/40 text-ok">
            <Info className="size-3" strokeWidth={2} />
          </span>
          Why this prediction?
        </span>
      }
      right={<button type="button" onClick={() => setExpanded((value) => !value)} aria-expanded={expanded} className="font-mono text-caption tracking-wide font-medium text-muted hover:text-[#aab7c4]">{expanded ? 'COLLAPSE' : 'EXPAND'}</button>}
    >
      {expanded && (
        <div className="space-y-4 p-3">
          {summary && <p className="text-caption text-muted">{summary}</p>}
          {contributions.map((item) => (
            <div key={item.feature}><p className="font-mono text-caption font-medium text-[#d8e0e8]">{item.feature}</p><p className="mt-1 text-caption text-muted">{item.text}</p></div>
          ))}
          {alertsCounted.map((alert) => <p key={alert.id || `${alert.type}-${alert.timestamp}`} className="text-caption text-muted">{alert.type} · {alert.age_minutes}m ago</p>)}
        </div>
      )}
    </Panel>
  )
}