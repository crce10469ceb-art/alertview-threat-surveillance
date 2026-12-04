export function downloadCsv(filename, rows) {
  const headers = ['timestamp', 'zone', 'camera', 'incident type', 'severity', 'confidence', 'status']
  const escape = (value) => `"${String(value).replaceAll('"', '""')}"`
  const csv = [headers, ...rows.map((row) => [row.timestamp, `Zone ${row.zoneId}`, row.camera, row.type, row.severity, `${row.confidence}%`, row.status])]
    .map((row) => row.map(escape).join(','))
    .join('\n')
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  URL.revokeObjectURL(url)
}