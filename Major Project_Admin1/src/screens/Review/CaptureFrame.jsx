import { User } from 'lucide-react'

export default function CaptureFrame({ capture, alt, watchlist = false }) {
  return (
    <figure className="min-w-0 text-center">
      <div className="relative aspect-video border border-[#303942] bg-[#141a20]">
        {capture.src ? (
          <img src={capture.src} alt={alt} className="size-full object-cover grayscale" onError={(event) => { event.currentTarget.style.display = 'none' }} />
        ) : watchlist ? (
          <div className="flex size-full items-center justify-center bg-[linear-gradient(135deg,#283039,#11161b)]">
            <User className="size-12 text-[#536171]" strokeWidth={1} />
          </div>
        ) : (
          <span className="block size-full bg-[linear-gradient(135deg,#687176,#161d21_42%,#394348_70%,#0c1014)] grayscale" />
        )}
        <span className="absolute top-[6px] left-[6px] h-[14px] w-[14px] border-t-[1.5px] border-l-[1.5px] border-ok" />
        <span className="absolute right-[6px] bottom-[6px] h-[14px] w-[14px] border-r-[1.5px] border-b-[1.5px] border-ok" />
        <span className="absolute bottom-[6px] left-[6px] border border-ok bg-background/85 px-1 py-0.5 font-mono text-micro font-bold tracking-wide text-ok uppercase">{capture.tag}</span>
      </div>
      <figcaption className="mt-1.5 text-caption text-[#b4bec8]">{capture.caption}</figcaption>
    </figure>
  )
}