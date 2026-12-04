import clsx from 'clsx'
import { SEVERITY } from '@/utils/severity'

export default function Badge({ tone, children, block = false }) {
  const styles = SEVERITY[tone]

  return (
    <span
      className={clsx(
        'border px-2 py-0.5 font-mono text-micro leading-none font-semibold tracking-wide uppercase',
        block && 'flex w-full justify-center',
        styles?.badge,
      )}
    >
      {children}
    </span>
  )
}