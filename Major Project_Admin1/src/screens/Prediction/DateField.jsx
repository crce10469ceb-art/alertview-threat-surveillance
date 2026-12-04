import { Calendar, ChevronDown } from 'lucide-react'
import { formatDisplayDate } from '@/utils/formatters'

export default function DateField({ value, onChange }) {
  const openPicker = (event) => event.currentTarget.showPicker?.()
  return (
    <div className="relative flex h-10 items-center border border-line bg-[#11161b] px-3 text-body text-[#c8d0d8]">
      <Calendar className="mr-2 size-3 text-muted" strokeWidth={1.75} />
      <span className="flex-1 text-center">{formatDisplayDate(value)}</span><ChevronDown className="size-3 text-muted" strokeWidth={1.75} />
      <input type="date" aria-label="Forecast date" value={value} onChange={(event) => onChange(event.target.value)} onClick={openPicker} className="absolute inset-0 opacity-0 [color-scheme:dark]" />
    </div>
  )
}