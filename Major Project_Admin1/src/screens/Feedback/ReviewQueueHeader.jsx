import Badge from '@/components/ui/Badge'

export default function ReviewQueueHeader({ openCount }) {
  return <div className="mt-5 flex items-center gap-2"><h2 className="text-ui font-bold text-white">Predictions awaiting review</h2><span aria-live="polite"><Badge tone="info">{openCount} Open</Badge></span></div>
}