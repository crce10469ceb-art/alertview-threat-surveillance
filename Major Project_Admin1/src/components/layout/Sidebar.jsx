import {
  Activity,
  CircleCheck,
  ClipboardCheck,
  Crosshair,
  LayoutGrid,
  LineChart,
  ShieldCheck,
} from 'lucide-react'
import { NavLink } from 'react-router-dom'
import clsx from 'clsx'

const NAV_ITEMS = [
  { to: '/', icon: LayoutGrid, label: 'Overview' },
  { to: '/zones', icon: Crosshair, label: 'Zone Detail' },
  { to: '/alerts', icon: Activity, label: 'Live Alerts' },
  { to: '/review', icon: CircleCheck, label: 'Review' },
  { to: '/prediction', icon: LineChart, label: 'Prediction' },
  { to: '/feedback', icon: ClipboardCheck, label: 'Feedback' },
]

export default function Sidebar() {
  return (
    <aside className="flex h-full w-16 shrink-0 flex-col border-r border-line bg-panel">
      <div className="flex h-12 items-center justify-center border-b border-ok">
        <ShieldCheck className="size-[18px] text-ok" strokeWidth={1.75} />
      </div>

      <nav className="flex flex-1 flex-col items-stretch gap-1 pt-2">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            aria-label={item.label}
            className={({ isActive }) =>
              clsx(
                'relative flex h-10 items-center justify-center',
                isActive ? 'text-ok' : 'text-muted hover:text-[#9aa8b8]',
              )
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <span className="absolute top-1/2 left-0 h-8 w-[2px] -translate-y-1/2 bg-ok" />
                )}
                <span
                  className={clsx(
                    'flex size-8 items-center justify-center',
                    isActive && 'bg-ok/10 ring-1 ring-ok/25',
                  )}
                >
                  <item.icon className="size-5" strokeWidth={1.75} />
                </span>
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="flex items-center justify-center pb-3">
        <div className="flex size-8 items-center justify-center border border-line bg-background font-mono text-micro font-semibold tracking-wide text-muted">
          AD
        </div>
      </div>
    </aside>
  )
}
