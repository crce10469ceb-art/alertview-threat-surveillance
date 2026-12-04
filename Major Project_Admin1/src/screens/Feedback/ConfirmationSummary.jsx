import { TrendingDown, TrendingUp } from 'lucide-react'
import BarSparkline from '@/components/ui/BarSparkline'
import { formatDelta } from '@/utils/feedbackStats'

export default function ConfirmationSummary({ summary }) {
  const positive = summary.deltaVsLastMonth >= 0
  const TrendIcon = positive ? TrendingUp : TrendingDown
  return <section className="grid min-h-[140px] border border-line border-l-[3px] border-l-ok bg-panel lg:grid-cols-[1fr_230px_340px]"><div className="flex flex-col justify-center px-6 py-5"><p className="font-mono text-body tracking-wide font-medium text-[#cbb98a] uppercase">Confirmation Rate · This Month</p><div className="mt-2 flex items-baseline gap-2"><strong className="text-display leading-none font-semibold text-white">{summary.rate}%</strong><span className="text-body text-[#718196]">of High predictions confirmed</span></div></div><div className="flex items-center justify-center gap-3 border-y border-line px-4 py-3 lg:border-x lg:border-y-0"><TrendIcon className={positive ? 'text-ok' : 'text-danger'} size={18} strokeWidth={1.75} /><div className="text-center"><p className={`text-ui font-semibold ${positive ? 'text-ok' : 'text-danger'}`}>{formatDelta(summary.deltaVsLastMonth)}</p><p className="text-micro text-muted">vs. last month</p></div></div><div className="flex h-[60px] w-full items-center px-5 py-3"><BarSparkline values={summary.trend} tone="active" height={60} labels={summary.trend.map((value, index) => `Week ${index + 1}: ${value}%`)} /></div></section>
}