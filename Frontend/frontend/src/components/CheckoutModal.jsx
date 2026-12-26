import { useState, useRef, useEffect } from 'react'
import { X, Zap, Swords, RotateCcw, Copy, ChevronDown, ChevronUp } from 'lucide-react'
import { toast } from 'sonner'
import { useQueryClient } from '@tanstack/react-query'
import { checkout } from '../api/orders'
import ErrorDialog from './ErrorDialog'

const STATUS_COLORS = {
  201: 'bg-green-500/20 text-green-400 border-green-500/30',
  200: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  409: 'bg-red-500/20 text-red-400 border-red-500/30',
  429: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
  err: 'bg-gray-500/20 text-gray-400 border-gray-500/30',
}

const REQ_STATES = {
  idle: 'Idle',
  sending: 'Sending',
  retrying: 'Retrying',
  locked: 'Locked',
  done: 'Done',
}

export default function CheckoutModal({ product, onClose, onTelemetry }) {
  const sale = product.active_flash_sale
  const max = sale ? sale.max_quantity_per_user : 10
  const [quantity, setQuantity] = useState(1)
  const [idempotencyKey] = useState(() => crypto.randomUUID())
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [warRoom, setWarRoom] = useState(false)
  const [showKeyDetails, setShowKeyDetails] = useState(false)
  const [warN, setWarN] = useState(10)
  const [warResults, setWarResults] = useState([])
  const [reqState, setReqState] = useState('idle')
  const [lastLatency, setLastLatency] = useState(null)
  const [retryCountdown, setRetryCountdown] = useState(null)
  const retryTimer = useRef(null)
  const qc = useQueryClient()

  useEffect(() => {
    return () => {
      if (retryTimer.current) clearInterval(retryTimer.current)
    }
  }, [])

  const startRetryCountdown = (seconds) => {
    setRetryCountdown(seconds)
    if (retryTimer.current) clearInterval(retryTimer.current)
    retryTimer.current = setInterval(() => {
      setRetryCountdown((c) => {
        if (c === null || c <= 1) {
          clearInterval(retryTimer.current)
          return null
        }
        return c - 1
      })
    }, 1000)
  }

  const handleResponse = (res) => {
    onTelemetry?.(res.status)
    if (res.status === 201) {
      toast.success('Order confirmed!')
      qc.invalidateQueries({ queryKey: ['products'] })
      qc.invalidateQueries({ queryKey: ['orders'] })
      onClose()
    } else if (res.status === 200) {
      toast.info('Duplicate request — existing order returned.')
      onClose()
    }
  }

  const handleError = (err) => {
    const s = err.response?.status
    onTelemetry?.(s)
    const msg = err.response?.data?.message || err.response?.data?.detail
    if (s === 409) setError(msg || 'Sold out!')
    else if (s === 429) {
      const wait = Number(err.response?.data?.retry_after || err.response?.headers?.['retry-after'] || 60)
      setError(`Rate limited. Retry in ${wait}s.`)
      startRetryCountdown(wait)
    } else if (s === 400) setError(msg || JSON.stringify(err.response?.data))
    else setError('Something went wrong.')
  }

  const buy = async () => {
    setLoading(true)
    setReqState('sending')
    const t0 = performance.now()
    try {
      const res = await checkout({ product_id: product.id, quantity }, idempotencyKey)
      setLastLatency(Math.round(performance.now() - t0))
      setReqState('done')
      handleResponse(res)
    } catch (err) {
      setLastLatency(Math.round(performance.now() - t0))
      setReqState(err.response?.status === 429 ? 'retrying' : 'idle')
      handleError(err)
    } finally {
      setLoading(false)
    }
  }

  const handleDoubleClick = async () => {
    setLoading(true)
    setReqState('locked')
    const payload = { product_id: product.id, quantity }
    const t0 = performance.now()
    const [r1, r2] = await Promise.allSettled([
      checkout(payload, idempotencyKey),
      checkout(payload, idempotencyKey),
    ])
    setLastLatency(Math.round(performance.now() - t0))
    const s1 = r1.status === 'fulfilled' ? r1.value.status : r1.reason?.response?.status
    const s2 = r2.status === 'fulfilled' ? r2.value.status : r2.reason?.response?.status
    onTelemetry?.(s1)
    onTelemetry?.(s2)
    if (s1 === 429 || s2 === 429) {
      const retryErr = r1.status === 'rejected' && s1 === 429 ? r1.reason : r2.reason
      const wait = Number(retryErr?.response?.data?.retry_after || retryErr?.response?.headers?.['retry-after'] || 60)
      startRetryCountdown(wait)
      setReqState('retrying')
    } else {
      setReqState('done')
    }
    toast.success(`Double-click: ${s1} + ${s2}`)
    qc.invalidateQueries({ queryKey: ['products'] })
    qc.invalidateQueries({ queryKey: ['orders'] })
    setLoading(false)
    if (s1 !== 429 && s2 !== 429) onClose()
  }

  const runWarRoom = async () => {
    const n = Math.min(Math.max(parseInt(warN, 10) || 10, 2), 50)
    setWarResults([])
    setLoading(true)
    setReqState('locked')

    const payload = { product_id: product.id, quantity }
    const keys = Array.from({ length: n }, () => crypto.randomUUID())

    const attempts = keys.map((key, i) => {
      const t0 = performance.now()
      return checkout(payload, key)
        .then((res) => ({ i, status: res.status, latency: Math.round(performance.now() - t0) }))
        .catch((err) => ({
          i,
          status: err.response?.status || 0,
          latency: Math.round(performance.now() - t0),
          retryAfter: Number(err.response?.data?.retry_after || err.response?.headers?.['retry-after'] || 0),
        }))
    })

    const results = await Promise.all(attempts)
    results.forEach((r) => onTelemetry?.(r.status))
    const maxRetry = Math.max(0, ...results.map((r) => r.retryAfter || 0))
    if (maxRetry > 0) {
      startRetryCountdown(maxRetry)
      setReqState('retrying')
    } else {
      setReqState('done')
    }
    setWarResults(results)
    setLoading(false)
    qc.invalidateQueries({ queryKey: ['products'] })
    qc.invalidateQueries({ queryKey: ['orders'] })
  }

  const copyKey = () => {
    navigator.clipboard.writeText(idempotencyKey)
    toast.success('Idempotency key copied.')
  }

  const unitPrice = sale ? sale.sale_price : product.price

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <ErrorDialog message={error} onClose={() => setError(null)} />
      <div className="bg-gray-800 border border-gray-700 rounded-2xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-white font-bold text-lg">Checkout</h2>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setWarRoom((w) => !w)}
              className={`flex items-center gap-1 text-xs font-semibold px-2 py-1 rounded-lg border transition-colors ${
                warRoom
                  ? 'bg-purple-500/20 text-purple-400 border-purple-500/30'
                  : 'text-gray-400 border-gray-600 hover:text-purple-400'
              }`}
            >
              <Swords size={12} /> War-Room
            </button>
            <button onClick={onClose} className="text-gray-400 hover:text-white" aria-label="Close">
              <X size={20} />
            </button>
          </div>
        </div>

        {/* Product info */}
        <div className="space-y-3 mb-4">
          <div>
            <p className="text-white font-semibold">{product.name}</p>
            <p className="text-gray-400 text-sm">{product.sku}</p>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-gray-400 text-sm">Unit Price</span>
            <div className="flex items-center gap-2">
              {sale && <span className="text-gray-500 text-sm line-through tabular-nums">${product.price}</span>}
              <span className="text-white font-bold tabular-nums">${unitPrice}</span>
              {sale && <Zap size={14} className="text-yellow-400" />}
            </div>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-gray-400 text-sm">Quantity</span>
            <div className="flex items-center gap-2">
              <button onClick={() => setQuantity((q) => Math.max(1, q - 1))} className="w-7 h-7 rounded-lg bg-gray-700 text-white hover:bg-gray-600 font-bold">−</button>
              <span className="text-white w-6 text-center tabular-nums">{quantity}</span>
              <button onClick={() => setQuantity((q) => Math.min(max, q + 1))} className="w-7 h-7 rounded-lg bg-gray-700 text-white hover:bg-gray-600 font-bold">+</button>
            </div>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-gray-400 text-sm">Total</span>
            <span className="text-white font-bold tabular-nums">${(parseFloat(unitPrice) * quantity).toFixed(2)}</span>
          </div>

          {/* Request state & latency */}
          <div className="flex items-center justify-between text-xs pt-1 border-t border-gray-700/60">
            <span className="text-gray-500">Request state</span>
            <div className="flex items-center gap-3">
              {lastLatency !== null && (
                <span className="text-gray-400 tabular-nums">{lastLatency}ms</span>
              )}
              <span className={`font-semibold ${
                reqState === 'sending' ? 'text-yellow-400' :
                reqState === 'locked' ? 'text-purple-400' :
                reqState === 'done' ? 'text-green-400' :
                reqState === 'retrying' ? 'text-orange-400' :
                'text-gray-400'
              }`}>
                {REQ_STATES[reqState] || 'Idle'}
              </span>
            </div>
          </div>

          {/* Toggleable / War-Room Idempotency-Key debug info */}
          <div>
            <button
              type="button"
              onClick={() => setShowKeyDetails((v) => !v)}
              className="flex items-center gap-1 text-xs text-gray-500 hover:text-gray-300"
            >
              {showKeyDetails || warRoom ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
              Idempotency-Key details
            </button>
            {(showKeyDetails || warRoom) && (
              <div className="mt-1.5 flex items-center justify-between gap-2 bg-gray-900 border border-gray-700 rounded-lg px-2.5 py-1.5">
                <code className="text-yellow-400 text-[11px] font-mono truncate">{idempotencyKey}</code>
                <button
                  type="button"
                  onClick={copyKey}
                  className="text-gray-400 hover:text-white shrink-0"
                  title="Copy Idempotency-Key"
                >
                  <Copy size={12} />
                </button>
              </div>
            )}
          </div>

          {retryCountdown !== null && (
            <div className="text-xs text-orange-400 text-center tabular-nums">
              Retry available in {retryCountdown}s
            </div>
          )}
        </div>

        {/* Normal actions */}
        {!warRoom && (
          <div className="flex gap-2">
            <button
              onClick={buy}
              disabled={loading || retryCountdown !== null}
              className="flex-1 bg-yellow-400 hover:bg-yellow-300 disabled:opacity-50 text-gray-900 font-bold py-2.5 rounded-xl text-sm transition-colors"
            >
              {loading ? 'Processing...' : 'Confirm Order'}
            </button>
            <button
              onClick={handleDoubleClick}
              disabled={loading || retryCountdown !== null}
              className="flex-1 bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-white font-bold py-2.5 rounded-xl text-xs transition-colors"
            >
              Simulate Double-Click (Send 2×)
            </button>
          </div>
        )}

        {/* War-Room panel */}
        {warRoom && (
          <div className="border border-purple-500/30 rounded-xl p-4 space-y-3 bg-purple-500/5">
            <p className="text-purple-400 font-bold text-sm flex items-center gap-1"><Swords size={14} /> War-Room Mode</p>
            <p className="text-gray-400 text-xs">Fire N parallel requests with unique keys. Measures real concurrency outcomes.</p>

            <div className="flex items-center gap-3">
              <label className="text-gray-400 text-xs">Parallel requests</label>
              <input
                type="number"
                min={2}
                max={50}
                value={warN}
                onChange={(e) => setWarN(e.target.value)}
                className="w-20 bg-gray-900 border border-gray-600 rounded-lg px-2 py-1 text-white text-sm tabular-nums focus:outline-none focus:border-purple-400"
              />
              <span className="text-gray-600 text-xs">(2–50)</span>
            </div>

            <button
              onClick={runWarRoom}
              disabled={loading}
              className="w-full bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-white font-bold py-2.5 rounded-xl text-sm transition-colors"
            >
              {loading ? 'Running...' : `Launch ${Math.min(Math.max(parseInt(warN, 10) || 10, 2), 50)} Requests`}
            </button>

            {warResults.length > 0 && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <p className="text-gray-400 text-xs font-semibold">Outcome Matrix</p>
                  <button onClick={() => setWarResults([])} className="text-gray-600 hover:text-gray-400" aria-label="Reset outcome matrix">
                    <RotateCcw size={12} />
                  </button>
                </div>
                <div className="grid grid-cols-4 gap-1">
                  {warResults.map((r) => (
                    <div
                      key={r.i}
                      className={`rounded-lg border p-1.5 text-center text-xs font-mono ${STATUS_COLORS[r.status] || STATUS_COLORS.err}`}
                    >
                      <div className="font-bold tabular-nums">{r.status || 'ERR'}</div>
                      <div className="opacity-60 tabular-nums">{r.latency}ms</div>
                    </div>
                  ))}
                </div>
                <div className="flex gap-2 flex-wrap pt-1">
                  {[201, 200, 409, 429].map((code) => {
                    const count = warResults.filter((r) => r.status === code).length
                    if (!count) return null
                    return (
                      <span key={code} className={`text-xs px-2 py-0.5 rounded-full border tabular-nums ${STATUS_COLORS[code]}`}>
                        {count}× {code}
                      </span>
                    )
                  })}
                  <span className="text-xs text-gray-500 tabular-nums ml-auto">
                    avg {Math.round(warResults.reduce((a, r) => a + r.latency, 0) / warResults.length)}ms
                  </span>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
