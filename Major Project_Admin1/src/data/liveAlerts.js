export const PAGE_SIZE = 8
export const INGEST_RATE = 18

const FIRST_ALERTS = [
  { id: 1, timestamp: '14:31:51.482', zoneId: 'C', camera: 'CAM-C12', type: 'Face Match', severity: 'danger', confidence: 91, status: 'pending' },
  { id: 2, timestamp: '14:29:07.116', zoneId: 'C', camera: 'CAM-C08', type: 'Weapon', severity: 'danger', confidence: 78, status: 'pending' },
  { id: 3, timestamp: '14:27:42.905', zoneId: 'B', camera: 'CAM-B04', type: 'Violence', severity: 'warning', confidence: 67, status: 'pending' },
  { id: 4, timestamp: '14:24:18.271', zoneId: 'C', camera: 'CAM-C03', type: 'Object', severity: 'caution', confidence: 54, status: 'reviewed' },
  { id: 5, timestamp: '14:22:03.814', zoneId: 'F', camera: 'CAM-F09', type: 'Loitering', severity: 'warning', confidence: 62, status: 'pending' },
  { id: 6, timestamp: '14:18:58.430', zoneId: 'A', camera: 'CAM-A02', type: 'Face Match', severity: 'observe', confidence: 38, status: 'reviewed' },
  { id: 7, timestamp: '14:16:42.122', zoneId: 'C', camera: 'CAM-C11', type: 'Violence', severity: 'caution', confidence: 48, status: 'reviewed' },
  { id: 8, timestamp: '14:09:16.737', zoneId: 'H', camera: 'CAM-H02', type: 'Object', severity: 'observe', confidence: 31, status: 'reviewed' },
]

const TYPES = ['Face Match', 'Weapon', 'Violence', 'Object', 'Loitering']
const SEVERITIES = ['danger', 'warning', 'caution', 'observe']

function confidenceFor(severity, index) {
  const ranges = { danger: [75, 95], warning: [60, 74], caution: [45, 59], observe: [25, 44] }
  const [minimum, maximum] = ranges[severity]
  return minimum + ((index * 3) % (maximum - minimum + 1))
}

function createGeneratedAlerts() {
  return Array.from({ length: 118 }, (_, index) => {
    const zoneId = String.fromCharCode(65 + ((index + 2) % 9))
    const severity = SEVERITIES[index % SEVERITIES.length]
    const totalSeconds = 14 * 60 * 60 + 4 * 60 - index * 41
    const hours = Math.floor(totalSeconds / 3600) % 24
    const minutes = Math.floor((totalSeconds % 3600) / 60)
    const seconds = totalSeconds % 60
    const milliseconds = (index * 137) % 1000
    const timestamp = [hours, minutes, seconds].map((part) => String(part).padStart(2, '0')).join(':') + `.${String(milliseconds).padStart(3, '0')}`
    const type = TYPES[index % TYPES.length]

    return {
      id: index + 9,
      timestamp,
      zoneId,
      camera: `CAM-${zoneId}${String((index % 12) + 1).padStart(2, '0')}`,
      type,
      severity,
      confidence: confidenceFor(severity, index),
      status: index % 3 === 0 ? 'pending' : 'reviewed',
    }
  })
}

export const liveAlerts = [...FIRST_ALERTS, ...createGeneratedAlerts()]