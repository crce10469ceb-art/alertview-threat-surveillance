export default function ConfidenceBar({ value }) {
  return (
    <div className="flex items-center gap-2">
      <span className="font-mono text-body font-bold text-[#d8e0e8]">{value}%</span>
      <span className="h-[3px] w-9 bg-[#27313d]">
        <span className="block h-full bg-info" style={{ width: `${value}%` }} />
      </span>
    </div>
  )
}