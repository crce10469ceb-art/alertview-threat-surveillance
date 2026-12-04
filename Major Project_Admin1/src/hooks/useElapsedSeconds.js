import { useEffect, useState } from 'react'

export default function useElapsedSeconds(initialSeconds = 0) {
  const [seconds, setSeconds] = useState(initialSeconds)

  useEffect(() => {
    setSeconds(initialSeconds)
    const startedAt = Date.now()
    const intervalId = window.setInterval(() => {
      setSeconds(initialSeconds + Math.floor((Date.now() - startedAt) / 1000))
    }, 1000)

    return () => window.clearInterval(intervalId)
  }, [initialSeconds])

  return seconds
}