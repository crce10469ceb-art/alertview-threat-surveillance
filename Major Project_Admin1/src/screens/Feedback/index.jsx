import { useState } from 'react'
import ConfirmationSummary from './ConfirmationSummary'
import FeedbackHeader from './FeedbackHeader'
import FeedbackNote from './FeedbackNote'
import ReviewQueue from './ReviewQueue'
import ReviewQueueHeader from './ReviewQueueHeader'
import { awaitingReview, confirmationSummary, period } from '@/data/feedback'
import { getOpenCount } from '@/utils/feedbackStats'

export default function Feedback() {
  const [decisions, setDecisions] = useState({})
  const openCount = getOpenCount(awaitingReview, decisions)
  const handleDecision = (id, decision) => setDecisions((current) => ({ ...current, [id]: decision }))
  const undo = (id) => setDecisions((current) => { const next = { ...current }; delete next[id]; return next })
  return <div className="min-w-0 px-6 py-6"><FeedbackHeader period={period} /><div className="mt-4"><ConfirmationSummary summary={confirmationSummary} /></div><ReviewQueueHeader openCount={openCount} /><ReviewQueue predictions={awaitingReview} decisions={decisions} onDecision={handleDecision} onUndo={undo} /><FeedbackNote /></div>
}