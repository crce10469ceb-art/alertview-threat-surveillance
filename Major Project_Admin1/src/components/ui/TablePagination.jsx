import { ChevronLeft, ChevronRight } from 'lucide-react'

export default function TablePagination({ shown, total, noun, page, pageCount, onPrev, onNext }) {
  return (
    <footer className="flex h-11 items-center justify-between border-t border-line px-3 font-mono text-caption font-medium text-muted">
      <span>Showing {shown} of {total} {noun}</span>
      <div className="flex items-center gap-2">
        <span>PAGE {String(page + 1).padStart(2, '0')} / {String(pageCount).padStart(2, '0')}</span>
        <button type="button" aria-label="Previous page" disabled={page === 0} onClick={onPrev} className="flex size-5 items-center justify-center border border-line disabled:cursor-not-allowed disabled:opacity-30 hover:border-[#4b5a68] focus-visible:ring-2 focus-visible:ring-ok">
          <ChevronLeft className="size-3" strokeWidth={1.75} />
        </button>
        <button type="button" aria-label="Next page" disabled={page >= pageCount - 1} onClick={onNext} className="flex size-5 items-center justify-center border border-line disabled:cursor-not-allowed disabled:opacity-30 hover:border-[#4b5a68] focus-visible:ring-2 focus-visible:ring-ok">
          <ChevronRight className="size-3" strokeWidth={1.75} />
        </button>
      </div>
    </footer>
  )
}