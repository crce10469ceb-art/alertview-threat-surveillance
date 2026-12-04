import { useEffect, useState } from 'react'
import { formatIST, nowIST } from '@/utils/time'

export function useUtcClock() {
  const [time, setTime] = useState(() => `${formatIST(nowIST(), { day: undefined, month: undefined, second: '2-digit' })} IST`)

  useEffect(() => {
    const id = setInterval(() => {
      setTime(`${formatIST(nowIST(), { day: undefined, month: undefined, second: '2-digit' })} IST`)
    }, 1000)

    return () => clearInterval(id)
  }, [])

  return time
}
