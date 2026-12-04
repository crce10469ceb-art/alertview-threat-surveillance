import { useEffect, useMemo, useState } from 'react'
import FilterSelect from '@/components/ui/FilterSelect'
import { getZoneStats } from '@/utils/zoneStats'
import ZoneCard from './ZoneCard'
import { useLiveWebSocket } from '@/hooks/useLiveWebSocket'
import { apiUrl } from '@/config/api'

const TIER_OPTIONS = [
  { value: 'all', label: 'All tiers' },
  { value: 'Green', label: 'Normal' },
  { value: 'Yellow', label: 'Yellow' },
  { value: 'Red', label: 'Red' },
]

const CAMERA_OPTIONS = [{ value: 'all', label: 'All cameras' }]

export default function Overview() {
  const [liveZones, setLiveZones] = useState([])
  const [cameraCount, setCameraCount] = useState(0)
  const [cameras, setCameras] = useState([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')
  const [tier, setTier] = useState('all')
  const [camera, setCamera] = useState('all')
  const { lastMessage } = useLiveWebSocket()

  useEffect(() => {
    let active = true
    Promise.all([
      fetch(apiUrl('/predictions/zones')),
      fetch(apiUrl('/cameras')),
    ])
      .then(async ([zonesResponse, camerasResponse]) => {
        if (!zonesResponse.ok) throw new Error(`Zone request failed: ${zonesResponse.status}`)
        if (!camerasResponse.ok) throw new Error(`Camera request failed: ${camerasResponse.status}`)
        const [zonePayload, cameraPayload] = await Promise.all([zonesResponse.json(), camerasResponse.json()])
        if (!active) return
        const alertResponse = await fetch(apiUrl('/alerts?limit=500'))
        if (!alertResponse.ok) throw new Error(`Alert request failed: ${alertResponse.status}`)
        const alerts = await alertResponse.json()
        const alertCounts = alerts.reduce((counts, alert) => {
          counts[alert.zoneId] = (counts[alert.zoneId] || 0) + 1
          return counts
        }, {})
        setLiveZones(zonePayload.map((zone) => ({
          id: zone.id,
          zoneCode: zone.zone_code,
          name: zone.display_name || zone.name,
          status: zone.tier === 'Red' ? 'critical' : zone.tier === 'Yellow' ? 'elevated' : 'normal',
          score: zone.score,
          tier: zone.tier,
          alerts: alertCounts[zone.id] || 0,
          updatedAt: zone.updated_at,
        })))
        setCameraCount(Array.isArray(cameraPayload) ? cameraPayload.length : 0)
        setCameras(Array.isArray(cameraPayload) ? cameraPayload : [])
        setError('')
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (lastMessage?.event === 'ZONE_TIER_CHANGED' && lastMessage.data?.zoneId) {
      setLiveZones((currentZones) => currentZones.map((zone) => (
        zone.id === lastMessage.data.zoneId
          ? {
            ...zone,
            status: lastMessage.data.newTier === 'Red' ? 'critical' : lastMessage.data.newTier === 'Yellow' ? 'elevated' : 'normal',
            tier: lastMessage.data.newTier,
            score: lastMessage.data.score,
            updatedAt: lastMessage.data.timestamp,
          }
          : zone
      )))
    }
    if (lastMessage?.type === 'zone_update' && lastMessage.zone_id) {
      setLiveZones((currentZones) => currentZones.map((zone) => (
        zone.id === lastMessage.zone_id
          ? { ...zone, status: lastMessage.tier === 'Red' ? 'critical' : lastMessage.tier === 'Yellow' ? 'elevated' : 'normal', tier: lastMessage.tier, score: lastMessage.score, updatedAt: lastMessage.updated_at }
          : zone
      )))
    }
    if (lastMessage?.event === 'NEW_ALERT' && lastMessage.data?.zoneId) {
      setLiveZones((currentZones) => currentZones.map((zone) => (
        zone.id === lastMessage.data.zoneId
          ? { ...zone, alerts: zone.alerts + 1, updatedAt: lastMessage.data.timestamp }
          : zone
      )))
    }
  }, [lastMessage])

  const stats = getZoneStats(liveZones)

  const cameraOptions = useMemo(() => ([
    ...CAMERA_OPTIONS,
    ...cameras.map((item) => ({ value: item.id, label: item.name || item.id })),
  ]), [cameras])

  const visibleZones = useMemo(() => {
    const zoneIdsForCamera = camera === 'all'
      ? null
      : new Set(cameras.filter((item) => item.id === camera).map((item) => item.zone_id))
    return liveZones.filter((zone) => (
      (tier === 'all' || zone.tier === tier)
      && (!zoneIdsForCamera || zoneIdsForCamera.has(zone.id))
    ))
  }, [liveZones, tier, camera, cameras])

  return (
    <div className="px-6 py-6">
      <div className="mb-5 flex items-end justify-between gap-4">
        <div>
          <p className="mb-1.5 font-mono text-caption tracking-wide font-medium text-muted uppercase">
            Network Overview / Live
          </p>
          <h1 className="text-h1 leading-none font-semibold text-white">
            Zone Risk Heatmap
          </h1>
        </div>

        <div className="flex items-center gap-5 pb-0.5 font-mono text-body tracking-wide">
          <span>
            <span className="font-semibold text-ok">{stats.normal}</span>
            <span className="ml-1.5 text-muted">NORMAL</span>
          </span>
          <span>
            <span className="font-semibold text-warn">{stats.warning}</span>
            <span className="ml-1.5 text-muted">YELLOW</span>
          </span>
          <span>
            <span className="font-semibold text-danger">{stats.danger}</span>
            <span className="ml-1.5 text-muted">RED</span>
          </span>
        </div>
      </div>

      <div className="mb-3 flex min-h-[46px] items-center justify-between border border-line bg-panel px-3 py-1">
        <div className="flex items-center gap-3">
          <span className="font-mono text-micro tracking-wide font-medium text-muted">
            FILTER VIEW
          </span>
          <FilterSelect
            label="Filter by tier"
            value={tier}
            onChange={setTier}
            options={TIER_OPTIONS}
          />
          <FilterSelect
            label="Filter by camera"
            value={camera}
            onChange={setCamera}
            options={cameraOptions}
          />
        </div>
        <span className="font-mono text-micro tracking-wide font-medium text-muted">
          AUTO-REFRESH · 05 SEC
        </span>
      </div>

      {isLoading && <p className="border border-line bg-panel p-4 font-mono text-body text-muted">Loading live zone data…</p>}
      {!isLoading && error && <p role="alert" className="border border-danger/40 bg-danger/10 p-4 font-mono text-body text-danger">Unable to load live zone data: {error}</p>}
      {!isLoading && !error && visibleZones.length === 0 && <p className="border border-line bg-panel p-4 font-mono text-body text-muted">No active zones are available.</p>}
      {!isLoading && !error && visibleZones.length > 0 && (
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
          {visibleZones.map((zone) => <ZoneCard key={zone.id} zone={zone} />)}
        </div>
      )}

      <p className="mt-4 font-mono text-micro tracking-wide font-medium text-muted uppercase">
        {stats.online} ZONES ONLINE
        <span className="mx-2">·</span>
        {cameraCount} CAMERAS CONNECTED
        <span className="mx-2">·</span>
        LAST ZONE UPDATE{' '}
        <span className="text-[#7d8c9e]">{liveZones[0]?.updatedAt || '—'}</span>
      </p>
    </div>
  )
}
