export default function ReviewHeader({ caseId, alertType = 'Face Match' }) {
  const subtitle = alertType === 'Face Match'
    ? 'Confirm or reject this potential watchlist match.'
    : alertType === 'Weapon'
      ? 'Confirm or reject this weapon detection.'
      : alertType === 'Violence'
        ? 'Confirm or reject this violence detection.'
        : alertType === 'Weapon & Violence'
          ? 'Confirm or reject this weapon and violence detection.'
          : 'Confirm or reject this alert.'

  return (
    <header className="text-center">
      <p className="mb-1.5 font-mono text-caption tracking-wide font-medium text-muted uppercase">Alert Verification / Case #{caseId}</p>
      <h1 className="text-h1 leading-none font-semibold text-white">Human review required</h1>
      <p className="mt-2 text-body text-[#718196]">{subtitle}</p>
    </header>
  )
}
