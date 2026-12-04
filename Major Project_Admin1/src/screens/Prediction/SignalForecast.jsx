import Panel from '@/components/ui/Panel'
import Switch from '@/components/ui/Switch'
import SignalForecastRow from './SignalForecastRow'

export default function SignalForecast({ signals, compare, onCompareChange }) {
  return (
    <Panel title={<span><span className="block">Signal Probability Forecast</span><span className="mt-1 block font-sans text-micro font-medium tracking-normal text-[#718196] normal-case">Predicted likelihood by incident class</span></span>} right={<span className="flex items-center gap-2"><Switch checked={compare} onChange={onCompareChange} label="Compare to last week" /><span className="text-micro font-bold tracking-wide text-[#b4bec8]">COMPARE TO LAST WEEK</span></span>}>
      <div className="space-y-6 p-5">{signals.map((signal) => <SignalForecastRow key={signal.id} signal={signal} compare={compare} />)}</div>
      {compare && <div className="flex gap-4 px-5 pb-4 font-mono text-micro text-[#718196]"><span className="flex items-center gap-1.5"><i className="h-[3px] w-3 bg-warn" /> Current forecast</span><span className="flex items-center gap-1.5"><i className="h-[3px] w-3 bg-white/15" /> Same window last week</span></div>}
    </Panel>
  )
}