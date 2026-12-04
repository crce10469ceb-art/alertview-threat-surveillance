import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiUrl } from '@/config/api'

// `/zones` has no zone of its own, so open the zone viewer on the most
// relevant live zone (highest tier first) instead of the legacy zone "C".
export default function ZonesRedirect() {
  const navigate = useNavigate()
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    fetch(apiUrl('/predictions/zones'))
      .then((response) => {
        if (!response.ok) throw new Error(`Zone request failed: ${response.status}`)
        return response.json()
      })
      .then((zones) => {
        if (cancelled) return
        const rank = { Red: 0, Yellow: 1, Green: 2 }
        const target = [...zones].sort((left, right) => (
          (rank[left.tier] ?? 3) - (rank[right.tier] ?? 3) || (right.score ?? 0) - (left.score ?? 0)
        ))[0]
        navigate(target ? `/zones/${encodeURIComponent(target.id)}` : '/', { replace: true })
      })
      .catch((requestError) => {
        if (cancelled) return
        console.error('[Zones] Could not resolve a zone:', requestError)
        setError('Could not load zones.')
      })
    return () => { cancelled = true }
  }, [navigate])

  if (error) {
    return <div className="px-6 py-6"><h1 className="text-h1 font-semibold text-white">{error}</h1></div>
  }

  return <div className="px-6 py-6 font-mono text-body text-muted">Loading zones...</div>
}
