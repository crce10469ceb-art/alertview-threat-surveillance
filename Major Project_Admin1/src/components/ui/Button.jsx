import clsx from 'clsx'

const VARIANTS = {
  'solid-ok': 'bg-ok text-background hover:bg-[#32d978]',
  outline: 'border border-white/15 text-[#b9b39b] hover:border-white/30 hover:bg-white/[0.03]',
  'solid-info': 'bg-info text-white hover:bg-[#5295f4]',
  ghost: 'text-muted hover:bg-white/[0.04] hover:text-[#d8e0e8]',
}

export default function Button({ variant = 'outline', size = 'md', className, children, ...props }) {
  return <button {...props} className={clsx('outline-none focus-visible:ring-2 focus-visible:ring-info', size === 'sm' ? 'h-[34px] px-3 text-caption' : 'h-10 px-4 text-ui', VARIANTS[variant], className)}>{children}</button>
}