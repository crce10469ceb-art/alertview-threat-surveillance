import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import Badge from '@/components/ui/Badge'
import RecentAlerts from './RecentAlerts'
import PredictionExplainer from './PredictionExplainer'
import SignalProbabilities from './SignalProbabilities'
import ThreatScoreChart from './ThreatScoreChart'
import { apiUrl, normalizeAlert } from '@/config/api'
import { useLiveWebSocket } from '@/hooks/useLiveWebSocket'

export default function ZoneDetail() {
  const { zoneId } = useParams()
  const [detail, setDetail] = useState(null)
  const [alerts, setAlerts] = useState([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')
  const { lastMessage } = useLiveWebSocket()

  useEffect(() => {
    let active = true
    Promise.all([
      fetch(apiUrl(`/predictions/zones/${encodeURIComponent(zoneId)}`)),
      fetch(apiUrl(`/alerts?zoneId=${encodeURIComponent(zoneId)}&limit=50`)),
    ])
      .then(async ([detailResponse, alertsResponse]) => {
        if (detailResponse.status === 404) throw new Error('Zone not found')
        if (!detailResponse.ok) throw new Error(`Zone request failed: ${detailResponse.status}`)
        if (!alertsResponse.ok) throw new Error(`Alert request failed: ${alertsResponse.status}`)
        const [detailPayload, alertPayload] = await Promise.all([detailResponse.json(), alertsResponse.json()])
        if (!active) return
        setDetail(detailPayload)
        setAlerts(alertPayload.map((alert) => normalizeAlert({
          ...alert,
          time: alert.timestamp,
          title: alert.type,
          camera: alert.camera,
        })))
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [zoneId])

  useEffect(() => {
    if (lastMessage?.type !== 'zone_update' || lastMessage.zone_id !== detail?.zone_id) return
    setDetail((current) => current ? {
      ...current,
      threat_score: lastMessage.score,
      tier: lastMessage.tier,
      status: lastMessage.status,
      generated_at: new Date().toISOString(),
    } : current)
  }, [lastMessage, detail?.zone_id])

  if (isLoading) {
    return <div className="px-6 py-6 font-mono text-body text-muted">Loading live zone analysis…</div>
  }

  if (error || !detail) {
    return (
      <div className="px-6 py-6">
        <h1 className="text-h1 font-semibold text-white">{error || 'Zone not found'}</h1>
        <Link to="/" className="mt-3 inline-block font-mono text-body text-ok hover:underline">BACK TO OVERVIEW</Link>
      </div>
    )
  }

  const tier = detail.tier === 'Red' ? 'danger' : detail.tier === 'Yellow' ? 'warning' : 'ok'
  const tierLabel = detail.tier || 'Green'
  const signals = detail.likelihoods || []
  const scoreHistory = (detail.trend_24h || []).map((point) => point.score)
  const contributions = detail.explanation?.factors || []

  return (
    <div className="px-6 py-6">
      <div className="mb-5 flex items-end justify-between gap-6">
        <div>
          <div className="mb-2 font-mono text-caption tracking-wide font-medium text-muted uppercase">
            <Link to="/" className="hover:text-ok">Zones</Link> / {detail.zone_code} / Live Analysis
          </div>
          <h1 className="text-h1 leading-none font-semibold text-white">{detail.display_name || detail.name}</h1>
        </div>
        <div className="flex items-end gap-3">
          <div className="text-right">
            <p className="font-mono text-caption tracking-wide font-medium text-muted">THREAT SCORE</p>
            <p className={`font-mono text-display leading-none ${tier === 'danger' ? 'text-danger' : tier === 'warning' ? 'text-warn' : 'text-ok'}`}>{detail.threat_score.toFixed(2)}</p>
          </div>
          <Badge tone={tier}>{tierLabel}</Badge>
        </div>
      </div>

      <div className="mb-2 grid grid-cols-1 gap-2 lg:grid-cols-[45%_55%]">
        <SignalProbabilities signals={signals} modelVersion={detail.model_version} />
        {scoreHistory.length > 1
          ? <ThreatScoreChart values={scoreHistory} />
          : <div className="border border-line bg-panel p-4 font-mono text-body text-muted">No 24-hour trend data is available yet.</div>}
      </div>
      <div className="mb-2">
        <RecentAlerts alerts={alerts} />
      </div>
      <PredictionExplainer contributions={contributions} summary={detail.explanation?.summary} alertsCounted={detail.explanation?.alerts_counted} />
    </div>
  )
}