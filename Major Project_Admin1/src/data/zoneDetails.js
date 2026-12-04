import { zones } from './zones'

const C_DETAIL = {
  threatScore: 0.72,
  modelVersion: 'V4.8',
  signals: [
    { label: 'Weapon', value: 78 },
    { label: 'Violence', value: 56 },
    { label: 'Abandoned object', value: 34 },
    { label: 'Face match', value: 91 },
  ],
  scoreHistory: [0.19, 0.16, 0.26, 0.23, 0.31, 0.28, 0.41, 0.36, 0.58, 0.48, 0.62, 0.55, 0.69, 0.66, 0.81, 0.72, 0.88, 0.8, 0.84],
  alerts: [
    { id: 1, time: '14:31:51', title: 'Watchlist face match detected', camera: 'CAM-C12', severity: 'danger' },
    { id: 2, time: '14:29:07', title: 'Possible weapon signature', camera: 'CAM-C08', severity: 'danger' },
    { id: 3, time: '14:24:18', title: 'Abandoned item stationary', camera: 'CAM-C03', severity: 'warning' },
    { id: 4, time: '14:16:42', title: 'Aggressive motion pattern', camera: 'CAM-C11', severity: 'caution' },
  ],
  contributions: [
    { label: 'Recent live alert', value: 0.31, tone: 'danger' },
    { label: 'Face match confidence', value: 0.26, tone: 'warning' },
    { label: 'Crowd density anomaly', value: 0.12, tone: 'caution' },
  ],
}

const SCORE_BY_STATUS = { normal: 0.22, elevated: 0.52, critical: 0.72 }

export const zoneDetails = { C: C_DETAIL }

export function getZoneDetail(zoneId) {
  if (zoneDetails[zoneId]) return zoneDetails[zoneId]
  const zone = zones.find((item) => item.id === zoneId)
  if (!zone) return null

  const threatScore = SCORE_BY_STATUS[zone.status]
  return {
    threatScore,
    modelVersion: 'V4.8',
    signals: [
      { label: 'Weapon', value: Math.round(threatScore * 70) },
      { label: 'Violence', value: Math.round(threatScore * 55) },
      { label: 'Abandoned object', value: Math.round(threatScore * 45) },
      { label: 'Face match', value: Math.round(threatScore * 80) },
    ],
    scoreHistory: Array.from({ length: 19 }, (_, index) => Math.max(0.08, threatScore - 0.1 + ((index * 7) % 5) / 100)),
    alerts: [],
    contributions: [
      { label: 'Recent live alert', value: zone.alerts ? 0.18 : 0.05, tone: zone.status === 'critical' ? 'danger' : 'warning' },
      { label: 'Face match confidence', value: threatScore * 0.3, tone: 'warning' },
      { label: 'Crowd density anomaly', value: threatScore * 0.15, tone: 'caution' },
    ],
  }
}