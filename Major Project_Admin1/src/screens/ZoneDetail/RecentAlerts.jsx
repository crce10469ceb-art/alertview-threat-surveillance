import Badge from '@/components/ui/Badge'
import Panel from '@/components/ui/Panel'
import AlertRow from './AlertRow'

export default function RecentAlerts({ alerts }) {
  return (
    <Panel
      title="Recent Alerts"
      right={<Badge tone="danger">{alerts.length} Events</Badge>}
      className="overflow-hidden"
    >
      <div className="grid grid-cols-1 md:grid-cols-2">
        {alerts.map((alert) => <AlertRow key={alert.id} alert={alert} />)}
      </div>
    </Panel>
  )
}