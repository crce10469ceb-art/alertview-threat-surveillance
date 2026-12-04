import { formatMonthLabel } from '@/utils/feedbackStats'

export default function FeedbackHeader({ period }) {
  return <header className="flex items-end justify-between gap-4"><div><p className="mb-1.5 font-mono text-caption tracking-wide font-medium text-muted uppercase">Model Operations / Officer Input</p><h1 className="text-h1 leading-none font-semibold text-white">Prediction Feedback</h1></div><span className="font-mono text-lead tracking-wide text-[#6f7f99]">{formatMonthLabel(period)}</span></header>
}