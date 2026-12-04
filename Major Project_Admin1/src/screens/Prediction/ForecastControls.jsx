import { Loader2 } from 'lucide-react'
import FilterSelect from '@/components/ui/FilterSelect'
import FormField from '@/components/ui/FormField'
import DateField from './DateField'
import { TIME_WINDOWS } from '@/data/predictions'

export default function ForecastControls({ query, zones, onChange, onPredict, isLoading }) {
  const zoneOptions = zones.map((zone) => ({ value: zone.id, label: `${zone.code || zone.id} — ${zone.name}` }))
  const windowOptions = TIME_WINDOWS.map((window) => ({ value: String(window.value), label: window.label }))
  return (
    <div className="mt-4 grid grid-cols-1 gap-3 border border-line bg-panel p-3 sm:grid-cols-2 lg:grid-cols-[1.4fr_1.1fr_1.1fr_auto] lg:items-end">
      <FormField label="Zone" htmlFor="forecast-zone"><FilterSelect id="forecast-zone" value={query.zoneId} onChange={(value) => onChange({ zoneId: value })} options={zoneOptions} label="Forecast zone" className="h-[30px] w-full" /></FormField>
      <FormField label="Date" htmlFor="forecast-date"><DateField value={query.date} onChange={(value) => onChange({ date: value })} /></FormField>
      <FormField label="Time window" htmlFor="forecast-window"><FilterSelect id="forecast-window" value={String(query.windowMinutes)} onChange={(value) => onChange({ windowMinutes: Number(value) })} options={windowOptions} label="Forecast time window" className="h-[30px] w-full" /></FormField>
      <button type="button" disabled={isLoading} onClick={onPredict} className="flex h-10 min-w-[140px] items-center justify-center gap-2 bg-info text-ui font-bold text-white outline-none hover:bg-[#5295f4] focus-visible:ring-2 focus-visible:ring-info disabled:cursor-wait disabled:opacity-60">{isLoading && <Loader2 className="size-4 animate-spin" strokeWidth={1.75} />}{isLoading ? 'Predicting…' : 'Predict'}</button>
    </div>
  )
}