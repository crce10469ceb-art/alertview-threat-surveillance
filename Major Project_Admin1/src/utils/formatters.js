export function formatDisplayDate(value) {
  return new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${value}T00:00:00Z`))
}

export function formatSigned(value) {
  return `${value >= 0 ? '+' : '-'}${Math.abs(value).toFixed(2)}`
}