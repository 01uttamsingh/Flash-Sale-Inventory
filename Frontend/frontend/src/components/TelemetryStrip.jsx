import { useState, useCallback } from 'react'

const LABELS = { 201: 'Created', 200: 'Idempotent', 409: 'Out of Stock', 429: 'Rate Limited' }
const COLORS = {
  201: 'text-green-400 bg-green-400/10 border-green-400/20',
  200: 'text-blue-400 bg-blue-400/10 border-blue-400/20',
  409: 'text-red-400 bg-red-400/10 border-red-400/20',
  429: 'text-orange-400 bg-orange-400/10 border-orange-400/20',
}

const INIT = { 201: 0, 200: 0, 409: 0, 429: 0 }

export function useTelemetry() {
  const [counts, setCounts] = useState(INIT)
  const [stockHistory, setStockHistory] = useState([])

  const record = useCallback((statusCode) => {
    const key = [201, 200, 409, 429].includes(statusCode) ? statusCode : null
    if (key) setCounts((c) => ({ ...c, [key]: c[key] + 1 }))
  }, [])

  const recordStock = useCallback((totalStock) => {
    setStockHistory((prev) => {
      if (prev.length > 0 && prev[prev.length - 1] === totalStock) return prev
      return [...prev.slice(-19), totalStock]
    })
  }, [])

  const reset = useCallback(() => {
    setCounts(INIT)
    setStockHistory([])
  }, [])

  return { counts, stockHistory, record, recordStock, reset }
}

function StockSparkline({ points }) {
  if (!points || points.length < 2) return null
  const width = 96
  const height = 22
  const min = Math.min(...points)
  const max = Math.max(...points)
  const range = max - min || 1
  const coords = points
    .map((val, i) => {
      const x = (i / (points.length - 1)) * width
      const y = height - 2 - ((val - min) / range) * (height - 4)
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')

  const delta = points[points.length - 1] - points[0]
  const stroke = delta < 0 ? '#facc15' : delta > 0 ? '#4ade80' : '#9ca3af'

  return (
    <div className="flex items-center gap-2 ml-auto" title="Catalog stock velocity">
      <span className="text-gray-500 text-xs">Stock trend</span>
      <svg width={width} height={height} className="overflow-visible">
        <polyline
          fill="none"
          stroke={stroke}
          strokeWidth="1.75"
          strokeLinejoin="round"
          strokeLinecap="round"
          points={coords}
        />
      </svg>
      <span className="text-gray-400 text-xs tabular-nums">{points[points.length - 1]}</span>
    </div>
  )
}

export default function TelemetryStrip({ counts, stockHistory = [] }) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  const hasSparkline = stockHistory.length >= 2
  if (total === 0 && !hasSparkline) return null

  return (
    <div className="bg-gray-900 border-b border-gray-800 px-4 py-2">
      <div className="max-w-7xl mx-auto flex items-center gap-3 flex-wrap">
        <span className="text-gray-500 text-xs font-semibold uppercase tracking-wide">
          Live Requests
        </span>
        {Object.entries(LABELS).map(([code, label]) => (
          <span
            key={code}
            className={`inline-flex items-center gap-1.5 text-xs font-mono font-semibold px-2 py-0.5 rounded-full border ${COLORS[code]}`}
          >
            <span className="tabular-nums">{counts[code]}</span>
            <span className="opacity-70">{code} {label}</span>
          </span>
        ))}
        {total > 0 && <span className="text-gray-600 text-xs tabular-nums">{total} total</span>}
        <StockSparkline points={stockHistory} />
      </div>
    </div>
  )
}
