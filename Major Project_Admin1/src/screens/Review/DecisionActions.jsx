import { CircleCheck, CircleX } from 'lucide-react'
import { useEffect, useRef } from 'react'

export default function DecisionActions({ decision, decisionTime, onDecision, onUndo, alertType = 'Face Match' }) {
  const bannerRef = useRef(null)
  const isFaceMatch = alertType === 'Face Match'
  const confirmedText = isFaceMatch
    ? 'Match confirmed · logged to audit trail'
    : 'Detection confirmed · logged to audit trail'
  const rejectedText = isFaceMatch
    ? 'Marked as not a match · logged to audit trail'
    : 'Marked as false alarm · logged to audit trail'

  useEffect(() => {
    if (decision) bannerRef.current?.focus()
  }, [decision])

  if (decision) {
    const confirmed = decision === 'confirmed'
    return (
      <div className="flex items-center gap-2 p-3">
        <div ref={bannerRef} tabIndex={-1} role="status" className={`flex h-[46px] min-w-0 flex-1 items-center gap-2 border px-3 text-body font-semibold outline-none ${confirmed ? 'border-ok/30 bg-ok/10 text-ok' : 'border-[#3a434d] bg-[#171c22] text-[#a4afbb]'}`}>
          {confirmed ? <CircleCheck className="size-4 shrink-0" strokeWidth={1.75} /> : <CircleX className="size-4 shrink-0" strokeWidth={1.75} />}
          <span className="truncate">{confirmed ? confirmedText : rejectedText}</span>
          <span className="ml-auto shrink-0 font-mono text-micro">{decisionTime}</span>
        </div>
        <button type="button" onClick={onUndo} className="px-1 font-mono text-caption text-muted underline-offset-2 hover:text-[#d8e0e8] hover:underline focus-visible:ring-2 focus-visible:ring-ok">Undo</button>
      </div>
    )
  }

  return (
    <div className="grid grid-cols-1 gap-2 p-3 sm:grid-cols-2 sm:gap-2">
      <button type="button" onClick={() => onDecision('confirmed')} className="flex h-[46px] items-center justify-center gap-2 bg-ok text-ui font-semibold text-background outline-none transition-colors hover:bg-[#32d978] focus-visible:ring-2 focus-visible:ring-ok focus-visible:ring-offset-2 focus-visible:ring-offset-panel">
        <CircleCheck className="size-4" strokeWidth={1.75} /> {isFaceMatch ? 'Confirm match' : 'Confirm detection'}
      </button>
      <button type="button" onClick={() => onDecision('rejected')} className="flex h-[46px] items-center justify-center gap-2 border border-white/15 text-ui font-semibold text-[#c5ced7] outline-none transition-colors hover:border-white/30 hover:bg-white/[0.03] focus-visible:ring-2 focus-visible:ring-ok">
        <CircleX className="size-4" strokeWidth={1.75} /> {isFaceMatch ? 'Reject, not a match' : 'Reject, false alarm'}
      </button>
    </div>
  )
}