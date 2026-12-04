import { Search } from 'lucide-react'

export default function SearchInput({ value, onChange, inputRef, placeholder, hint }) {
  return (
    <div className="flex h-[30px] min-w-0 items-center border border-line bg-[#11161b] px-2">
      <Search className="mr-2 size-3.5 shrink-0 text-muted" strokeWidth={1.75} />
      <input ref={inputRef} aria-label="Search watchlist" value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} className="min-w-0 flex-1 bg-transparent text-body font-medium text-[#d8e0e8] outline-none placeholder:text-muted" />
      {hint && <span className="ml-2 shrink-0 border border-line px-1.5 py-0.5 font-mono text-micro text-muted">{hint}</span>}
    </div>
  )
}