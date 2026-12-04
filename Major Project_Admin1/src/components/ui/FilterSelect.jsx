import { ChevronDown } from 'lucide-react'

export default function FilterSelect({ value, onChange, options, label, className = '', id }) {
  return (
    <div className="relative">
      <select
        aria-label={label}
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`h-[38px] appearance-none border border-line bg-background pl-3 pr-8 font-sans text-ui leading-none text-[#c8d0d8] outline-none ${className}`}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown
        className="pointer-events-none absolute top-1/2 right-1.5 size-3 -translate-y-1/2 text-muted"
        strokeWidth={1.75}
      />
    </div>
  )
}
