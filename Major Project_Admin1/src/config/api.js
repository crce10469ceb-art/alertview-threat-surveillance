function getDefaultApiBaseUrl() {
  if (typeof window === 'undefined') return 'http://127.0.0.1:8000'
  // Prefer IPv4: on Windows, "localhost" can resolve to ::1, where another
  // service (e.g. a Docker port proxy) may be listening on port 8000.
  const hostname = window.location.hostname === 'localhost' ? '127.0.0.1' : window.location.hostname
  return `${window.location.protocol}//${hostname}:8000`
}

export const API_BASE_URL = import.meta.env.VITE_API_URL || getDefaultApiBaseUrl()

export function apiUrl(path) {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

export function backendAssetUrl(path) {
  if (!path) return null
  if (/^https?:\/\//.test(path)) return path
  return apiUrl(path)
}

export function normalizeAlert(alert) {
  return {
    ...alert,
    snapshot_path: backendAssetUrl(alert.snapshot_path),
    thumbnail: backendAssetUrl(alert.snapshot_path),
  }
}
