export default function Panel({ title, right, children, className = '' }) {
  return (
    <section className={`border border-line bg-panel ${className}`}>
      <header className="flex min-h-[38px] items-center justify-between border-b border-line px-3">
        <h2 className="font-mono text-body font-bold tracking-wide text-[#d8e0e8] uppercase">
          {title}
        </h2>
        {right}
      </header>
      {children}
    </section>
  )
}