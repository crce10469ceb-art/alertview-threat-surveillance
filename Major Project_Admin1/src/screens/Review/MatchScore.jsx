import clsx from 'clsx'

function getMatchTier(score) {
  if (score >= 80) return 'ok'
  if (score >= 50) return 'warning'
  return 'danger'
}

const TIER_STYLES = {
  ok: { text: 'text-ok', line: 'bg-ok', glow: 'shadow-[0_0_10px_#22c55e]' },
  warning: { text: 'text-warn', line: 'bg-warn', glow: 'shadow-[0_0_10px_#f59e0b]' },
  danger: { text: 'text-danger', line: 'bg-danger', glow: 'shadow-[0_0_10px_#ef4444]' },
}

export default function MatchScore({ score }) {
  const styles = TIER_STYLES[getMatchTier(score)]

  return (
    <div className="flex items-center justify-center gap-2 self-center">
      <span className={clsx('hidden h-px flex-1 sm:block', styles.line)} />
      <div className="flex w-[74px] shrink-0 flex-col items-center">
        <span className={clsx('font-mono text-display leading-none font-medium', styles.text)}>{score}%</span>
        <span className={clsx('mt-1 font-mono text-micro font-bold tracking-wide', styles.text)}>MATCH</span>
        <span className={clsx('mt-2 size-2 rounded-full ring-4 ring-ok/10', styles.line, styles.glow)} />
      </div>
      <span className={clsx('hidden h-px flex-1 sm:block', styles.line)} />
    </div>
  )
}