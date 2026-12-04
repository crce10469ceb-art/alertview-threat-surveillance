function getInitials(name) {
  return name.split(' ').map((part) => part[0]).join('').slice(0, 2).toUpperCase()
}

export default function Avatar({ name, src, size = 'size-7' }) {
  if (src) return <img src={src} alt={`${name} avatar`} className={`${size} shrink-0 rounded-full object-cover`} />
  return <span className={`${size} flex shrink-0 items-center justify-center rounded-full border border-line bg-[#202830] font-mono text-micro font-semibold text-[#c0cad4]`} aria-label={`${name} initials`}>{getInitials(name)}</span>
}