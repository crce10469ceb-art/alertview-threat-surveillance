import AlertTableRow, { ALERT_GRID_CLASSES } from './AlertTableRow'

const COLUMNS = ['Timestamp', 'Zone', 'Camera ID', 'Incident Type', 'Severity', 'Confidence', 'Snapshot', 'Status']

export default function AlertsTable({ alerts }) {
  return (
    <div role="table" aria-label="Live alert feed" className="overflow-x-auto bg-panel">
      <div role="row" className={`${ALERT_GRID_CLASSES} h-[38px] border-b border-line bg-[#10151a] font-mono text-micro tracking-wide font-medium text-muted uppercase`}>
        {COLUMNS.map((column) => <span role="columnheader" key={column} className="flex items-center px-2.5">{column}</span>)}
      </div>
      <div role="rowgroup">
        {alerts.length > 0 ? alerts.map((alert) => <AlertTableRow key={alert.id} alert={alert} />) : (
          <div role="row" className="flex h-[220px] items-center justify-center text-body text-muted">
            <span role="cell">No events match the selected filters</span>
          </div>
        )}
      </div>
    </div>
  )
}