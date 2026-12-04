import { Bell } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { useUtcClock } from '@/hooks/useUtcClock'
import { getPageTitle } from '@/utils/pageTitle'
import { APP_NAME } from '@/config/app'
import { apiUrl } from '@/config/api'

export default function Topbar() {
  const clock = useUtcClock()
  const { pathname } = useLocation()
  const section = getPageTitle(pathname)
  const [dangerAlerts, setDangerAlerts] = useState(0)

  useEffect(() => {
    let active = true
    const loadDangerCount = () => {
      fetch(apiUrl('/alerts/active-danger-count'))
        .then((response) => {
          if (!response.ok) throw new Error(`Danger count request failed: ${response.status}`)
          return response.json()
        })
        .then((payload) => {
          if (active) setDangerAlerts(payload.count)
        })
        .catch((error) => {
          console.error('Unable to load topbar danger count', error)
          if (active) setDangerAlerts(0)
        })
    }
    loadDangerCount()
    const timer = setInterval(loadDangerCount, 30000)
    return () => { active = false; clearInterval(timer) }
  }, [])

  return (
    <header className="relative flex h-[60px] shrink-0 items-center border-b border-line bg-panel px-5">
      <div className="flex items-center gap-3">
        <span className="text-ui font-bold tracking-wide text-white">
          {APP_NAME}
        </span>
        <span className="h-3 w-px bg-line" />
        <span className="font-mono text-micro tracking-wide font-medium text-muted">
          {section}
        </span>
      </div>

      <div className="absolute top-1/2 left-1/2 flex -translate-x-1/2 -translate-y-1/2 items-baseline gap-2">
        <span className="text-lead leading-none font-semibold text-danger">
          {dangerAlerts}
        </span>
        <span className="text-micro font-semibold tracking-wide text-danger uppercase">
          Active Danger Alerts
        </span>
      </div>

      <div className="ml-auto flex items-center gap-4">
        <div className="flex items-center gap-2">
          <span className="size-[7px] rounded-full bg-ok shadow-[0_0_8px_#22c55e]" />
          <span className="text-micro font-bold tracking-wide text-ok uppercase">
            All Systems Live
          </span>
        </div>
        <span className="font-mono text-micro text-[#8b9aab]">{clock}</span>
        <button
          type="button"
          aria-label="Notifications"
          className="relative flex size-8 items-center justify-center text-muted"
        >
          <Bell className="size-4" strokeWidth={1.75} />
          <span className="absolute top-1.5 right-1.5 size-1.5 rounded-full bg-danger" />
        </button>
      </div>
    </header>
  )
}
