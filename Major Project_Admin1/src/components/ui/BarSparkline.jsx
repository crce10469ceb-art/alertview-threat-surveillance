import { SEVERITY } from '@/utils/severity'

export default function BarSparkline({ values, tone, height = 44, labels = [] }) {
  const max = Math.max(...values, 1)
  const styles = SEVERITY[tone] ?? SEVERITY.ok
  return <div role="img" aria-label={`Confirmation rate trend, ${values.length} periods`} className="flex h-full w-full items-end gap-1.5" style={{ height }}>{values.map((value, index) => <span key={`${value}-${index}`} title={labels[index] ?? `Period ${index + 1}: ${value}%`} className={`min-w-0 flex-1 ${styles.bar} opacity-60`} style={{ height: `${Math.max(40, value / max * 100)}%` }} />)}</div>
}