import { useEffect, useRef } from 'react'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'

export function useSSE({ onEvent, onPollFallback, pollInterval = 5000 }) {
  const esRef = useRef(null)
  const pollRef = useRef(null)

  useEffect(() => {
    const startPolling = () => {
      if (pollRef.current) return
      pollRef.current = setInterval(() => onPollFallback?.(), pollInterval)
    }

    try {
      const es = new EventSource(`${BASE_URL}/events/stream/`)
      esRef.current = es

      ;['stock_updated', 'flash_sale_changed', 'order_cancelled'].forEach((type) => {
        es.addEventListener(type, (e) => {
          try { onEvent?.(type, JSON.parse(e.data)) } catch {}
        })
      })

      es.onerror = () => { es.close(); startPolling() }
    } catch {
      startPolling()
    }

    return () => {
      esRef.current?.close()
      if (pollRef.current) clearInterval(pollRef.current)
    }
  }, [])
}
