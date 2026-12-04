export const SEVERITY = {
  high: {
    text: 'text-danger',
    badge: 'border-danger/35 bg-danger/10 text-danger',
    bar: 'bg-danger',
  },
  medium: {
    text: 'text-warn',
    badge: 'border-warn/35 bg-warn/10 text-warn',
    bar: 'bg-warn',
  },
  low: {
    text: 'text-caution',
    badge: 'border-caution/35 bg-caution/10 text-caution',
    bar: 'bg-caution',
  },
  danger: {
    text: 'text-danger',
    badge: 'border-danger/35 bg-danger/10 text-danger',
    bar: 'bg-danger',
  },
  warning: {
    text: 'text-warn',
    badge: 'border-warn/35 bg-warn/10 text-warn',
    bar: 'bg-warn',
  },
  caution: {
    text: 'text-caution',
    badge: 'border-caution/35 bg-caution/10 text-caution',
    bar: 'bg-caution',
  },
  observe: {
    text: 'text-[#8793a0]',
    badge: 'border-[#3a434d] bg-[#171c22] text-[#8793a0]',
    bar: 'bg-[#8793a0]',
  },
  info: {
    text: 'text-info',
    badge: 'border-info/30 bg-info/10 text-info',
    bar: 'bg-info',
  },
  ok: {
    text: 'text-ok',
    badge: 'border-ok/35 bg-ok/10 text-ok',
    bar: 'bg-ok',
  },
  active: {
    text: 'text-ok',
    badge: 'border-ok/35 bg-ok/10 text-ok',
    bar: 'bg-ok',
  },
  review: {
    text: 'text-warn',
    badge: 'border-warn/35 bg-warn/10 text-warn',
    bar: 'bg-warn',
  },
  inactive: {
    text: 'text-[#8793a0]',
    badge: 'border-[#3a434d] bg-[#171c22] text-[#8793a0]',
    bar: 'bg-[#8793a0]',
  },
  forecastHigh: {
    text: 'text-danger',
    badge: 'border-danger/35 bg-danger/10 text-danger',
    bar: 'bg-danger',
  },
  forecastMedium: {
    text: 'text-warn',
    badge: 'border-warn/35 bg-warn/10 text-warn',
    bar: 'bg-warn',
  },
  forecastLow: {
    text: 'text-ok',
    badge: 'border-ok/35 bg-ok/10 text-ok',
    bar: 'bg-ok',
  },
}

export function getSignalLevel(value) {
  if (value >= 70) return 'high'
  if (value >= 40) return 'medium'
  return 'low'
}

export function getScoreTier(score) {
  if (score >= 0.7) return 'danger'
  if (score >= 0.45) return 'warning'
  return 'ok'
}