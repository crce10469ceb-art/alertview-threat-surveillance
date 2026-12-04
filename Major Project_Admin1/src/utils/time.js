const IST_OPTIONS = { timeZone: 'Asia/Kolkata' }

export function nowIST() {
  return new Date()
}

// Live WebSocket events send `timestamp` as "HH:MM:SS.mmm" (time only),
// while REST payloads send full ISO strings. Normalise both, and never
// hand an invalid Date to Intl (it throws RangeError and blanks the page).
function toDate(value) {
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value
  if (!value) return null
  if (typeof value === 'string' && /^\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(value)) {
    const today = new Intl.DateTimeFormat('en-CA', IST_OPTIONS).format(new Date())
    const date = new Date(`${today}T${value}+05:30`)
    return Number.isNaN(date.getTime()) ? null : date
  }
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatIST(value, options = {}) {
  const date = toDate(value)
  if (!date) return '—'
  return new Intl.DateTimeFormat('en-IN', {
    ...IST_OPTIONS,
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
    ...options,
  }).format(date)
}

export function isTodayIST(value) {
  const date = toDate(value)
  if (!date) return false
  const dayFormat = new Intl.DateTimeFormat('en-CA', IST_OPTIONS)
  return dayFormat.format(date) === dayFormat.format(nowIST())
}
