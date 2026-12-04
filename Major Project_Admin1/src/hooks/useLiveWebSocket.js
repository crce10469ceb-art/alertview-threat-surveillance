import { useEffect, useRef, useState, useCallback } from 'react'
import { API_BASE_URL } from '@/config/api'

function getDefaultWsUrl() {
  if (typeof window === 'undefined') return 'ws://127.0.0.1:8000/ws/live'
  return `${API_BASE_URL.replace(/^http/, 'ws')}/ws/live`
}

export function useLiveWebSocket(onMessageCallback) {
  const [isConnected, setIsConnected] = useState(false)
  const [lastMessage, setLastMessage] = useState(null)
  const wsRef = useRef(null)
  const reconnectTimeoutRef = useRef(null)

  const connect = useCallback(() => {
    const wsUrl = import.meta.env.VITE_WS_URL || getDefaultWsUrl()
    try {
      const ws = new WebSocket(wsUrl)
      wsRef.current = ws

      ws.onopen = () => {
        setIsConnected(true)
        console.log('[WebSocket] Connected to Surveillance Live Stream:', wsUrl)
      }

      ws.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data)
          setLastMessage(parsed)
          if (onMessageCallback) {
            onMessageCallback(parsed)
          }
        } catch (e) {
          console.debug('[WebSocket] Non-JSON message:', event.data)
        }
      }

      ws.onclose = () => {
        setIsConnected(false)
        console.warn('[WebSocket] Connection closed. Reconnecting in 3 seconds...')
        reconnectTimeoutRef.current = setTimeout(connect, 3000)
      }

      ws.onerror = (err) => {
        console.error('[WebSocket] Error:', err)
        ws.close()
      }
    } catch (e) {
      console.error('[WebSocket] Failed to instantiate WebSocket:', e)
      reconnectTimeoutRef.current = setTimeout(connect, 3000)
    }
  }, [onMessageCallback])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current)
      }
      if (wsRef.current) {
        wsRef.current.close()
      }
    }
  }, [connect])

  return { isConnected, lastMessage }
}
