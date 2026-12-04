export function getOpenCount(predictions, decisions) {
  return predictions.filter((prediction) => !decisions[prediction.id]).length
}

export function formatTimeWindow(start, end) {
  return `${start}-${end}`
}

export function formatMonthLabel(value) {
  return new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${value}-01T00:00:00Z`)).toUpperCase()
}

export function formatDelta(value) {
  return `${value >= 0 ? '+' : ''}${value.toFixed(1)}%`
}