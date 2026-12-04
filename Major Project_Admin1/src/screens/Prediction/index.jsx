import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import PredictionHeader from './PredictionHeader'
import ForecastControls from './ForecastControls'
import SignalForecast from './SignalForecast'
import CompositeTier from './CompositeTier'
import ForecastExplainer from './ForecastExplainer'
import { apiUrl } from '@/config/api'

export default function Prediction() {
  const [searchParams] = useSearchParams()
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())
  const [query, setQuery] = useState(() => ({ zoneId: searchParams.get('zone') || '', date: today, windowMinutes: 60 }))
  const [zones, setZones] = useState([])
  const [modelInfo, setModelInfo] = useState(null)
  const [forecast, setForecast] = useState(null)
  const [compare, setCompare] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([
      fetch(apiUrl('/predictions/zones')),
      fetch(apiUrl('/predictions/model/info')),
    ])
      .then(async ([zonesResponse, modelResponse]) => {
        if (!zonesResponse.ok) throw new Error(`Zone request failed: ${zonesResponse.status}`)
        if (!modelResponse.ok) throw new Error(`Model request failed: ${modelResponse.status}`)
        return Promise.all([zonesResponse.json(), modelResponse.json()])
      })
      .then(([payload, modelPayload]) => {
        if (!active) return
        setZones(payload)
        setQuery((current) => ({ ...current, zoneId: payload.some((zone) => zone.id === current.zoneId) ? current.zoneId : payload[0]?.id || '' }))
        setModelInfo(modelPayload)
      })
      .catch((requestError) => {
        if (active) setError(requestError.message)
      })
    return () => {
      active = false
    }
  }, [])

  const requestForecast = (nextQuery) => {
    if (!nextQuery.zoneId) return
    setIsLoading(true)
    setError('')
    const target = nextQuery.date === today ? new Date().toISOString() : `${nextQuery.date}T00:00:00`
    const path = `/predictions/zones/${encodeURIComponent(nextQuery.zoneId)}`
    Promise.all([
      fetch(apiUrl(`${path}/forecast?datetime=${encodeURIComponent(target)}&window=${nextQuery.windowMinutes}`)),
      fetch(apiUrl(path)),
    ])
      .then(async ([forecastResponse, detailResponse]) => {
        if (!forecastResponse.ok) throw new Error(`Forecast request failed: ${forecastResponse.status}`)
        if (!detailResponse.ok) throw new Error(`Zone detail request failed: ${detailResponse.status}`)
        return Promise.all([forecastResponse.json(), detailResponse.json()])
      })
      .then(([payload, detail]) => {
        setForecast({ ...payload, countedAlerts: detail.explanation?.alerts_counted || [] })
      })
      .catch((requestError) => setError(requestError.message))
      .finally(() => setIsLoading(false))
  }

  const handlePredict = () => requestForecast(query)

  useEffect(() => {
    if (query.zoneId) requestForecast(query)
  }, [query.zoneId, query.date, query.windowMinutes])

  return (
    <div className="min-w-0 px-6 py-6">
      <PredictionHeader modelInfo={modelInfo} />
      <ForecastControls zones={zones.map((zone) => ({ id: zone.id, code: zone.zone_code, name: zone.display_name || zone.name }))} query={query} onChange={(change) => setQuery((current) => ({ ...current, ...change }))} onPredict={handlePredict} isLoading={isLoading} />
      {error && <p role="alert" className="mt-2 border border-danger/40 bg-danger/10 p-4 font-mono text-body text-danger">Unable to load forecast: {error}</p>}
      {!forecast && !isLoading && !error && <p className="mt-2 border border-line bg-panel p-4 font-mono text-body text-muted">Choose a zone and forecast window to request a live prediction.</p>}
      {forecast && (
        <>
          {forecast.basis === 'temporal_prior' && <p className="mt-2 border border-line bg-panel p-3 font-mono text-caption text-muted">Live alerts are not included for future times.</p>}
          <div aria-live="polite" aria-busy={isLoading} className={`mt-2 grid min-w-0 gap-2 transition-opacity lg:grid-cols-[1fr_195px] ${isLoading ? 'opacity-60' : 'opacity-100'}`}>
            <SignalForecast signals={forecast.signals} compare={compare} onCompareChange={setCompare} />
            <CompositeTier forecast={forecast} />
          </div>
          <div className="mt-2"><ForecastExplainer contributions={forecast.contributions} countedAlerts={forecast.countedAlerts} /></div>
        </>
      )}
    </div>
  )
}