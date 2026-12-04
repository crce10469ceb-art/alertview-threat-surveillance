import CaseCardHeader from './CaseCardHeader'
import DecisionActions from './DecisionActions'
import MatchComparison from './MatchComparison'

export default function CaseCard({ reviewCase, receivedSeconds, decision, decisionTime, onDecision, onUndo }) {
  const alertType = reviewCase.alertType || 'Face Match'

  return (
    <section className="w-full border border-line bg-panel shadow-[0_20px_60px_rgba(0,0,0,0.5)]">
      <CaseCardHeader priority={reviewCase.priority} receivedSeconds={receivedSeconds} caseId={reviewCase.id} />
      <MatchComparison
        liveCapture={reviewCase.liveCapture}
        matchScore={reviewCase.matchScore}
        confidenceLabel={reviewCase.confidenceLabel || 'Face match confidence'}
        subjectLabel={reviewCase.subjectLabel || 'Matched ID'}
        subjectValue={reviewCase.subjectValue || reviewCase.watchlistMatch?.tag || 'Unmatched'}
        details={reviewCase.details}
        camera={reviewCase.camera.split(' / ')[0]}
      />
      <div className="border-t border-line">
        <DecisionActions
          decision={decision}
          decisionTime={decisionTime}
          onDecision={onDecision}
          onUndo={onUndo}
          alertType={alertType}
        />
      </div>
    </section>
  )
}
