import { useEffect, useMemo, useState } from 'react'
import AlertsToolbar from './AlertsToolbar'
import AlertsTable from './AlertsTable'
import TablePagination from '@/components/ui/TablePagination'
import { INGEST_RATE, PAGE_SIZE } from '@/data/liveAlerts'
import { filterAlerts } from '@/utils/alertFilters'
import { downloadCsv } from '@/utils/exportCsv'
import { useLiveWebSocket } from '@/hooks/useLiveWebSocket'
import { apiUrl, normalizeAlert } from '@/config/api'
import { isTodayIST } from '@/utils/time'

export default function LiveAlerts() {
  const [alerts, setAlerts] = useState([])
  const [severity, setSeverity] = useState('all')
  const [zone, setZone] = useState('all')
  const [page, setPage] = useState(0)
  const [faceDetection, setFaceDetection] = useState(null)
  const { lastMessage } = useLiveWebSocket()

  const fetchAlerts = () => {
    fetch(apiUrl('/alerts?limit=500'))
      .then((response) => {
        if (!response.ok) throw new Error(`Alerts request failed: ${response.status}`)
        return response.json()
      })
      .then((savedAlerts) => {
        setAlerts(savedAlerts.map(normalizeAlert))
      })
      .catch((error) => console.error('[Alerts] Could not load saved alerts:', error))
  }

  useEffect(() => {
    fetchAlerts()
  }, [])

  useEffect(() => {
    if (lastMessage?.event !== 'FACE_DETECTED' || !lastMessage.data?.matches?.length) return undefined
    setFaceDetection(lastMessage.data)
    const clearTimer = setTimeout(() => setFaceDetection(null), 10000)
    return () => clearTimeout(clearTimer)
  }, [lastMessage])

  useEffect(() => {
    if (lastMessage?.event !== 'NEW_ALERT' || !lastMessage.data?.id) return
    const incomingAlert = normalizeAlert(lastMessage.data)
    setAlerts((currentAlerts) => {
      if (currentAlerts.some((alert) => alert.id === incomingAlert.id)) return currentAlerts
      return [incomingAlert, ...currentAlerts]
    })
  }, [lastMessage])

  const filteredAlerts = useMemo(() => filterAlerts(alerts, { severity, zone }).filter((alert) => isTodayIST(alert.timestamp)), [alerts, severity, zone])
  const totalPages = Math.max(1, Math.ceil(filteredAlerts.length / PAGE_SIZE))
  const visibleAlerts = filteredAlerts.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)

  const updateSeverity = (value) => { setSeverity(value); setPage(0) }
  const updateZone = (value) => { setZone(value); setPage(0) }

  return (
    <div className="min-w-0 px-6 py-6">
      <div className="mb-4 flex items-end justify-between gap-4">
        <div>
          <p className="mb-1.5 font-mono text-caption tracking-wide font-medium text-muted uppercase">Intelligence / Global</p>
          <h1 className="text-h1 leading-none font-semibold text-white">Live Alert Feed</h1>
        </div>
        <div className="flex items-center gap-2 pb-0.5 font-mono text-caption font-semibold tracking-wide text-ok uppercase">
          <span className="size-[6px] rounded-full bg-ok shadow-[0_0_8px_#22c55e]" />
          Live Ingest · {INGEST_RATE} Events/Min
        </div>
      </div>

      <AlertsToolbar
        severity={severity}
        zone={zone}
        onSeverityChange={updateSeverity}
        onZoneChange={updateZone}
        onExport={() => downloadCsv('alertview-alert-log.csv', filteredAlerts)}
        onAlertCreated={fetchAlerts}
      />
      {faceDetection && (
        <div className="mb-2 border border-ok/30 bg-ok/5 px-4 py-3 font-mono text-caption text-ok" aria-live="polite">
          FACE DETECTED · ZONE {faceDetection.zoneId} · {faceDetection.matches.map((match) => (
            <span key={`${match.match_id || 'unknown'}-${match.confidence}`}>
              {match.name || 'Unknown'} ({Math.round((match.confidence || 0) * 100)}%)
            </span>
          ))}
          <span className="ml-2 text-muted">IDENTITY MATCH ONLY · HUMAN REVIEW REQUIRED</span>
        </div>
      )}
      <div className="border border-line bg-panel">
        <AlertsTable alerts={visibleAlerts} />
        <TablePagination shown={visibleAlerts.length} total={filteredAlerts.length} noun="events" page={page} pageCount={totalPages} onPrev={() => setPage(page - 1)} onNext={() => setPage(page + 1)} />
      </div>
    </div>
  )
}