import ReviewQueueRow from './ReviewQueueRow'

export default function ReviewQueue({ predictions, decisions, onDecision, onUndo }) {
  if (!predictions.length) return <div className="mt-2 border border-line bg-panel px-4 py-14 text-center text-body text-muted">All caught up. No predictions awaiting review.</div>
  return <ul role="list" className="mt-2 overflow-x-auto border border-line bg-panel">{predictions.map((prediction, index) => <ReviewQueueRow key={prediction.id} prediction={prediction} index={index} decision={decisions[prediction.id]} onDecision={onDecision} onUndo={onUndo} />)}</ul>
}