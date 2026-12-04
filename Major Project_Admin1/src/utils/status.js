export const STATUS = {
  normal: {
    label: 'NORMAL',
    card: 'border-line bg-ok/[0.08] border-l-ok',
    badge: 'border-ok/25 bg-ok/10 text-ok',
    meta: 'text-ok',
    dot: 'bg-ok',
  },
  elevated: {
    label: 'ELEVATED',
    card: 'border-line bg-warn/[0.10] border-l-warn',
    badge: 'border-warn/30 bg-warn/10 text-warn',
    meta: 'text-warn',
    dot: 'bg-warn',
  },
  critical: {
    label: 'CRITICAL',
    card: 'border-danger/50 bg-danger/[0.12] border-l-danger',
    badge: 'border-danger/35 bg-danger/15 text-danger',
    meta: 'text-danger',
    dot: 'bg-danger',
  },
}
