import { Info } from 'lucide-react'

export default function FeedbackNote() {
  return <div className="mt-3 flex items-center gap-2 text-micro text-[#718196]"><span className="flex size-[18px] items-center justify-center border border-info/60 bg-info/10 text-info"><Info size={11} /></span><span>Your feedback is used to improve future model performance and is stored in the audit log.</span></div>
}