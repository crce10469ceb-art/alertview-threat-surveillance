export function filterAlerts(alerts, { severity, zone }) {
  return alerts.filter((alert) => {
    const severityMatches = severity === 'all' || alert.severity === severity
    const zoneMatches = zone === 'all' || alert.zoneId === zone
    return severityMatches && zoneMatches
  })
}