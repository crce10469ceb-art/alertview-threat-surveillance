export default function FormField({ label, htmlFor, children }) {
  return (
    <label htmlFor={htmlFor} className="block min-w-0">
      <span className="mb-1.5 block font-mono text-micro tracking-wide font-medium text-muted uppercase">{label}</span>
      {children}
    </label>
  )
}