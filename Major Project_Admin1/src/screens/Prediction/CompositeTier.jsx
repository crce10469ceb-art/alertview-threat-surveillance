import Badge from '@/components/ui/Badge'
import Panel from '@/components/ui/Panel'

export default function CompositeTier({ forecast }) {
  const tier = forecast.tier === 'Red'
    ? { label: 'Red', tone: 'danger' }
    : forecast.tier === 'Yellow'
      ? { label: 'Yellow', tone: 'warning' }
      : { label: 'Green', tone: 'ok' }
  const horizon = forecast.horizonMinutes >= 60 ? forecast.horizonMinutes % 60 === 0 && forecast.horizonMinutes >= 120 ? `${forecast.horizonMinutes / 60} HR` : `${forecast.horizonMinutes} MIN` : `${forecast.horizonMinutes} MIN`
  return <Panel className="h-full"><div className="p-5"><p className="font-mono text-caption tracking-wide font-medium text-muted">COMPOSITE THREAT TIER</p><p className="mt-2 font-mono text-display leading-none font-bold text-[#e6edf3]">{forecast.composite.toFixed(2)}</p><div className="mt-3"><Badge tone={tier.tone}>{tier.label}</Badge></div><div className="mt-4"><InfoRow label="Forecast horizon" value={horizon} /><InfoRow label="Generated" value={new Date(forecast.generatedAt).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} /></div></div></Panel>
}

function InfoRow({ label, value }) { return <div className="flex h-8 items-center justify-between border-b border-line font-mono text-micro last:border-b-0"><span className="text-muted uppercase">{label}</span><span className="font-bold text-[#d8e0e8]">{value}</span></div> }