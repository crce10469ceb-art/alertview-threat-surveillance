import { useEffect, useState, useRef } from 'react'
import { Calendar, ChevronDown, Download, Upload, Video, Loader2 } from 'lucide-react'
import FilterSelect from '@/components/ui/FilterSelect'
import { apiUrl } from '@/config/api'

const SEVERITY_OPTIONS = [
  { value: 'all', label: 'All severities' },
  { value: 'danger', label: 'Danger' },
  { value: 'warning', label: 'Warning' },
  { value: 'caution', label: 'Caution' },
  { value: 'observe', label: 'Observe' },
]

export default function AlertsToolbar({ severity, zone, onSeverityChange, onZoneChange, onExport, onAlertCreated }) {
  const [zones, setZones] = useState([])
  const [isUploading, setIsUploading] = useState(false)
  const [uploadStatus, setUploadStatus] = useState(null)
  const fileInputRef = useRef(null)

  useEffect(() => {
    fetch(apiUrl('/predictions/zones'))
      .then((response) => {
        if (!response.ok) throw new Error(`Zone request failed: ${response.status}`)
        return response.json()
      })
      .then(setZones)
      .catch((error) => console.error('Unable to load alert zone filters', error))
  }, [])

  const zoneOptions = [
    { value: 'all', label: 'All zones' },
    ...zones.map((item) => ({ value: item.id, label: item.zone_code || item.id })),
  ]

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return

    setIsUploading(true)
    setUploadStatus(`Analyzing ${file.name}...`)

    const formData = new FormData()
    formData.append('file', file)
    formData.append('camera_id', 'CAM-BANDSTAND-TEST')
    formData.append('ipeto', 'true')

    try {
      const response = await fetch(apiUrl('/stream/process-video'), {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        throw new Error(`Upload failed with status: ${response.status}`)
      }

      const data = await response.json()
      const behavior = data.behavior_result || {}
      const evalData = data.evaluation || {}

      if (data.alert_created) {
        setUploadStatus(`Detection complete! ${evalData.severity?.toUpperCase()} alert created (${evalData.rule_name || behavior.label})`)
      } else {
        setUploadStatus(`Analysis complete: ${behavior.label || 'No threat detected'}`)
      }

      if (onAlertCreated && data.alert_id) {
        onAlertCreated()
      }
    } catch (err) {
      console.error('Video upload error:', err)
      setUploadStatus(`Upload failed: ${err.message}`)
    } finally {
      setIsUploading(false)
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
      setTimeout(() => setUploadStatus(null), 8000)
    }
  }

  return (
    <div className="mb-3 flex min-h-[60px] flex-wrap items-center gap-3 border border-line bg-panel px-3 py-2">
      <span className="font-mono text-micro tracking-wide font-medium text-muted">FILTER</span>
      <FilterSelect label="Filter by severity" value={severity} onChange={onSeverityChange} options={SEVERITY_OPTIONS} className="h-[32px]" />
      <FilterSelect label="Filter by zone" value={zone} onChange={onZoneChange} options={zoneOptions} className="h-[32px]" />
      <button type="button" className="flex h-[38px] items-center gap-2 border border-line bg-background px-3 text-body text-[#c8d0d8] outline-none transition-colors hover:border-[#394552] focus-visible:ring-2 focus-visible:ring-ok">
        <Calendar className="size-3 text-muted" strokeWidth={1.75} />
        <span>Today, 00:00 — Now</span>
        <ChevronDown className="size-3 text-muted" strokeWidth={1.75} />
      </button>

      {/* Upload Video for Behavioral / Threat Analysis */}
      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        accept="video/mp4,video/avi,video/mov,video/mkv,video/webm"
        className="hidden"
      />
      <button
        type="button"
        disabled={isUploading}
        onClick={() => fileInputRef.current?.click()}
        className="flex h-[38px] items-center gap-1.5 border border-line bg-[#151b21] px-3 text-body font-semibold text-[#38bdf8] outline-none transition-colors hover:border-[#38bdf8] hover:bg-[#38bdf8]/10 focus-visible:ring-2 focus-visible:ring-ok disabled:opacity-50"
      >
        {isUploading ? (
          <Loader2 className="size-3 animate-spin" strokeWidth={2} />
        ) : (
          <Video className="size-3" strokeWidth={1.75} />
        )}
        <span>{isUploading ? 'Analyzing Video...' : 'Upload Video to Detect'}</span>
      </button>

      {uploadStatus && (
        <span className="font-mono text-caption text-[#38bdf8] font-medium animate-pulse">
          {uploadStatus}
        </span>
      )}

      <button type="button" onClick={onExport} className="ml-auto flex h-[38px] items-center gap-1.5 border border-line px-3 text-body font-semibold text-[#c8d0d8] outline-none transition-colors hover:border-[#4b5a68] hover:bg-white/[0.03] focus-visible:ring-2 focus-visible:ring-ok">
        <Download className="size-3" strokeWidth={1.75} />
        Export log
      </button>
    </div>
  )
}