export default function Switch({ checked, onChange, label }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)} className={`relative h-3.5 w-7 shrink-0 border outline-none transition-colors focus-visible:ring-2 focus-visible:ring-info ${checked ? 'border-info bg-info/40' : 'border-line bg-background'}`}>
      <span className={`absolute top-[2px] size-2 ${checked ? 'right-[2px] bg-info' : 'left-[2px] bg-muted'}`} />
    </button>
  )
}