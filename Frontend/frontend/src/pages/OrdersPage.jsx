import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ShoppingBag, X, Copy, XCircle } from 'lucide-react'
import { toast } from 'sonner'
import { getOrders, cancelOrder } from '../api/orders'
import ErrorDialog from '../components/ErrorDialog'

const STATUS_COLOR = {
  CONFIRMED: 'text-green-400 bg-green-400/10',
  PENDING: 'text-yellow-400 bg-yellow-400/10',
  FAILED: 'text-red-400 bg-red-400/10',
  CANCELLED: 'text-gray-400 bg-gray-400/10',
}

const BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'

function buildCurl(order) {
  return `curl -X POST ${BASE_URL}/orders/checkout/ \\
  -H "Authorization: Bearer <your_token>" \\
  -H "Content-Type: application/json" \\
  -H "Idempotency-Key: ${order.idempotency_key}" \\
  -d '{"product_id": "${order.product}", "quantity": ${order.quantity}}'`
}

function OrderDrawer({ order, onClose, onCancel, cancelling }) {
  const curl = buildCurl(order)
  const copy = (text) => { navigator.clipboard.writeText(text); toast.success('Copied!') }

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div className="relative bg-gray-800 border-l border-gray-700 w-full max-w-md h-full overflow-y-auto p-6 space-y-5 shadow-2xl">
        <div className="flex items-center justify-between">
          <h2 className="text-white font-bold text-lg">Order Details</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-white"><X size={20} /></button>
        </div>

        {/* Status */}
        <span className={`inline-block text-xs font-semibold px-2 py-1 rounded-full ${STATUS_COLOR[order.status]}`}>
          {order.status}
        </span>

        {/* Fields */}
        <div className="space-y-3 text-sm">
          {[
            ['Order ID', order.id],
            ['Product', order.product_name],
            ['SKU', order.product_sku],
            ['Quantity', order.quantity],
            ['Unit Price', `$${order.unit_price}`],
            ['Pricing Breakdown', `${order.quantity} × $${order.unit_price} = $${order.total_price}`],
            ['Total', `$${order.total_price}`],
            ['Created', new Date(order.created_at).toLocaleString()],
          ].map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4">
              <span className="text-gray-400 shrink-0">{label}</span>
              <span className="text-white font-mono text-xs break-all text-right tabular-nums">{value}</span>
            </div>
          ))}
        </div>

        {/* Idempotency key */}
        <div className="bg-gray-900 rounded-xl p-3 border border-gray-700">
          <div className="flex items-center justify-between mb-1">
            <p className="text-gray-400 text-xs font-semibold uppercase tracking-wide">Idempotency Key</p>
            <button onClick={() => copy(order.idempotency_key)} className="text-gray-400 hover:text-white"><Copy size={13} /></button>
          </div>
          <code className="text-yellow-400 text-xs font-mono break-all">{order.idempotency_key}</code>
        </div>

        {/* cURL replay */}
        <div className="bg-gray-900 rounded-xl p-3 border border-gray-700">
          <div className="flex items-center justify-between mb-1">
            <p className="text-gray-400 text-xs font-semibold uppercase tracking-wide">cURL Replay</p>
            <button onClick={() => copy(curl)} className="text-gray-400 hover:text-white"><Copy size={13} /></button>
          </div>
          <pre className="text-green-400 text-xs font-mono whitespace-pre-wrap break-all">{curl}</pre>
        </div>

        {/* Cancel */}
        {order.can_cancel && (
          <button
            onClick={() => onCancel(order.id)}
            disabled={cancelling}
            className="w-full flex items-center justify-center gap-2 bg-red-500/10 hover:bg-red-500/20 border border-red-500/30 text-red-400 font-semibold py-2.5 rounded-xl text-sm transition-colors disabled:opacity-50"
          >
            <XCircle size={16} />
            {cancelling ? 'Cancelling...' : 'Cancel Order'}
          </button>
        )}
      </div>
    </div>
  )
}

export default function OrdersPage() {
  const qc = useQueryClient()
  const { data, isLoading } = useQuery({
    queryKey: ['orders'],
    queryFn: () => getOrders().then((r) => r.data),
  })
  const [selected, setSelected] = useState(null)
  const [cancelling, setCancelling] = useState(false)
  const [error, setError] = useState(null)

  const orders = data || []

  const handleCancel = async (orderId) => {
    setCancelling(true)
    try {
      await cancelOrder(orderId)
      toast.success('Order cancelled.')
      qc.invalidateQueries({ queryKey: ['orders'] })
      qc.invalidateQueries({ queryKey: ['products'] })
      setSelected(null)
    } catch (err) {
      setError(err.response?.data?.message || 'Failed to cancel order.')
    } finally {
      setCancelling(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-950">
      <ErrorDialog message={error} onClose={() => setError(null)} />
      <div className="max-w-5xl mx-auto px-4 py-8">
        <div className="flex items-center gap-2 mb-6">
          <ShoppingBag size={20} className="text-yellow-400" />
          <h1 className="text-white font-bold text-xl">My Orders</h1>
        </div>

        {isLoading ? (
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="bg-gray-800 rounded-xl h-16 animate-pulse" />
            ))}
          </div>
        ) : orders.length === 0 ? (
          <p className="text-gray-500 text-center py-16">No orders yet.</p>
        ) : (
          <div className="space-y-3">
            {orders.map((order) => (
              <button
                key={order.id}
                onClick={() => setSelected(order)}
                className="w-full bg-gray-800 border border-gray-700 hover:border-gray-500 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center gap-3 text-left transition-colors"
              >
                <div className="flex-1 min-w-0">
                  <p className="text-white font-semibold text-sm truncate">{order.product_name}</p>
                  <p className="text-gray-500 text-xs font-mono mt-0.5 truncate">{order.id}</p>
                </div>
                <div className="flex items-center gap-4 text-sm shrink-0">
                  <div className="text-center">
                    <p className="text-gray-400 text-xs">Qty</p>
                    <p className="text-white font-semibold tabular-nums">{order.quantity}</p>
                  </div>
                  <div className="text-center">
                    <p className="text-gray-400 text-xs">Total</p>
                    <p className="text-white font-semibold tabular-nums">${order.total_price}</p>
                  </div>
                  <span className={`text-xs font-semibold px-2 py-1 rounded-full ${STATUS_COLOR[order.status] || STATUS_COLOR.PENDING}`}>
                    {order.status}
                  </span>
                </div>
                <p className="text-gray-600 text-xs shrink-0">{new Date(order.created_at).toLocaleString()}</p>
              </button>
            ))}
          </div>
        )}
      </div>

      {selected && (
        <OrderDrawer
          order={selected}
          onClose={() => setSelected(null)}
          onCancel={handleCancel}
          cancelling={cancelling}
        />
      )}
    </div>
  )
}
