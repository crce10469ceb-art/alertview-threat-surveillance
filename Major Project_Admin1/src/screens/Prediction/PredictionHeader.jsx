import Badge from '@/components/ui/Badge'

export default function PredictionHeader({ modelInfo }) {
  const modelLabel = modelInfo ? `${modelInfo.mode} · ${modelInfo.data_basis}` : 'Model status unavailable'
  return (
    <header className="flex items-end justify-between gap-4">
      <div><p className="mb-1.5 font-mono text-caption tracking-wide font-medium text-muted uppercase">Analytics / Forecast Model</p><h1 className="text-h1 leading-none font-semibold text-white">Zone Threat Prediction Explorer</h1></div>
      <Badge tone={modelInfo ? 'ok' : 'warning'}>{modelLabel}</Badge>
    </header>
  )
}