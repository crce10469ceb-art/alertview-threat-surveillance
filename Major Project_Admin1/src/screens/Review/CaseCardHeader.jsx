import Badge from '@/components/ui/Badge'

export default function CaseCardHeader({ priority, receivedSeconds, caseId }) {
  return (
    <header className="flex h-[50px] items-center justify-between border-b border-line px-4">
      <div className="flex items-center gap-2">
        <Badge tone={priority}>{priority} priority</Badge>
        <span className="font-mono text-micro tracking-wide font-medium text-muted uppercase">Received {receivedSeconds} sec ago</span>
      </div>
      <span className="font-mono text-caption font-bold text-[#b4bec8]">{caseId}</span>
    </header>
  )
}