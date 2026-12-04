export default function Thumbnail({ src, size = 'size-12' }) {
  if (src) {
    return <img src={src} alt="" className={`${size} shrink-0 border border-line object-cover grayscale`} />
  }

  return <span className={`${size} shrink-0 border border-line bg-[linear-gradient(135deg,#303840,#0c1014_48%,#4b5358)] grayscale`} aria-hidden="true" />
}