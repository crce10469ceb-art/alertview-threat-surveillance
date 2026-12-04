import { ChevronRight } from 'lucide-react'
import Badge from '@/components/ui/Badge'
import Thumbnail from '@/components/ui/Thumbnail'

export default function AlertRow({ alert }) {
  return (
    <button type="button" className="flex h-[52px] min-w-0 items-center gap-2 border-b border-line text-left transition-colors last:border-b-0 hover:bg-white/[0.03]">
      <Thumbnail src={alert.thumbnail} size="size-[52px]" />
      <span className="w-[72px] shrink-0 font-mono text-caption text-[#7f9ab5]">{alert.time}</span>
      <span className="min-w-0 flex-1 truncate text-body font-semibold text-[#e1e7ec]">{alert.title}</span>
      <span className="hidden shrink-0 font-mono text-micro tracking-wide text-muted sm:inline">{alert.camera}</span>
      <Badge tone={alert.severity}>{alert.severity}</Badge>
      <ChevronRight className="mr-2 size-3 shrink-0 text-muted" strokeWidth={1.5} />
    </button>
  )
}