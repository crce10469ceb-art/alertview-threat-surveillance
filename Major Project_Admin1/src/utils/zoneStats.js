export function getZoneStats(zones) {
  const counts = { normal: 0, elevated: 0, critical: 0 }
  let dangerAlerts = 0

  for (const zone of zones) {
    counts[zone.status] += 1
    if (zone.status === 'critical') {
      dangerAlerts += zone.alerts
    }
  }

  return {
    normal: counts.normal,
    warning: counts.elevated,
    danger: counts.critical,
    dangerAlerts,
    online: zones.length,
  }
}
