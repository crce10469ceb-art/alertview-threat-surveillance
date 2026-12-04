import { useEffect } from 'react'

export default function useHotkey(combo, handler) {
  useEffect(() => {
    const onKeyDown = (event) => {
      const isMac = navigator.platform.toLowerCase().includes('mac')
      const modifier = isMac ? event.metaKey : event.ctrlKey
      if (modifier && event.key.toLowerCase() === combo.toLowerCase()) {
        event.preventDefault()
        handler(event)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [combo, handler])
}