import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'

export default function Modal({ open, title, onClose, children }) {
  const panelRef = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    panelRef.current?.focus()
    const onKeyDown = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, onClose])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 px-4" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section ref={panelRef} role="dialog" aria-modal="true" aria-labelledby="modal-title" tabIndex={-1} className="w-full max-w-[420px] border border-line bg-panel shadow-[0_20px_60px_rgba(0,0,0,0.6)] outline-none">
        <header className="flex h-11 items-center justify-between border-b border-line px-3">
          <h2 id="modal-title" className="font-mono text-body font-bold tracking-wide text-[#d8e0e8] uppercase">{title}</h2>
          <button type="button" aria-label="Close modal" onClick={onClose} className="text-muted hover:text-[#d8e0e8] focus-visible:ring-2 focus-visible:ring-info"><X className="size-4" strokeWidth={1.75} /></button>
        </header>
        {children}
      </section>
    </div>
  )
}