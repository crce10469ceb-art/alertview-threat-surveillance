export const DEFAULT_CASE_ID = 'FM-2049'

export const reviewCases = {
  'FM-2049': {
    id: 'FM-2049',
    priority: 'high',
    receivedSecondsAgo: 41,
    matchScore: 91,
    zoneId: 'C',
    camera: 'CAM-C12 / Entry 04',
    timestamp: '2026-06-18 14:31:51 UTC',
    signals: 'Elevated crowd density, prior alert',
    liveCapture: { tag: 'CAM-C12 · LIVE', caption: 'Live Capture', src: undefined },
    watchlistMatch: { tag: 'WL-8841', caption: 'Watchlist Match', src: undefined },
    details: [
      { label: 'Timestamp', value: '2026-06-18 14:31:51 UTC', mono: true },
      { label: 'Camera', value: 'CAM-C12 / Entry 04', mono: true },
      { label: 'Zone', value: 'Zone C — Bus Terminal' },
      { label: 'Concurrent signals', value: 'Elevated crowd density, prior alert' },
    ],
  },
}

export function getReviewCase(caseId) {
  return reviewCases[caseId]
}