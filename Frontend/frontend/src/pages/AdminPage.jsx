import { useState } from 'react'
import { toast } from 'sonner'
import { useQueryClient, useQuery } from '@tanstack/react-query'
import { LayoutDashboard, AlertTriangle, Plus, Copy } from 'lucide-react'
import { createProduct, createFlashSale, getProducts, restockProduct } from '../api/products'
import ErrorDialog from '../components/ErrorDialog'

const inputCls = 'w-full bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-yellow-400'
const labelCls = 'text-gray-400 text-sm block mb-1'

function toLocalDatetimeInput(date) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function hasOverlap(existingSales, newStart, newEnd, productId) {
  if (!newStart || !newEnd || !productId) return false
  const s = new Date(newStart).getTime()
  const e = new Date(newEnd).getTime()
  return existingSales
    .filter((fs) => String(fs.product || fs.product_id) === String(productId) && fs.is_active)
    .some((fs) => {
      const fs_s = new Date(fs.start_time).getTime()
      const fs_e = new Date(fs.end_time).getTime()
      return s < fs_e && e > fs_s
    })
}

export default function AdminPage() {
  const [tab, setTab] = useState('product')
  const qc = useQueryClient()
  const [error, setError] = useState(null)

  const [productForm, setProductForm] = useState({ name: '', sku: '', description: '', price: '', stock_quantity: '' })
  const [saleForm, setSaleForm] = useState({ product: '', sale_price: '', start_time: '', end_time: '', max_quantity_per_user: 1 })
  const [loading, setLoading] = useState(false)
  const [restocking, setRestocking] = useState(null)

  const { data: products } = useQuery({
    queryKey: ['products'],
    queryFn: () => getProducts().then((r) => r.data),
  })

  const allFlashSales = (products || []).flatMap((p) =>
    (p.flash_sales || []).map((fs) => ({ ...fs, product_id: p.id, product_name: p.name }))
  )

  const selectedProduct = (products || []).find((p) => p.id === saleForm.product)
  const discountPct = selectedProduct && saleForm.sale_price
    ? Math.round((1 - parseFloat(saleForm.sale_price) / parseFloat(selectedProduct.price)) * 100)
    : null
  const overlap = hasOverlap(allFlashSales, saleForm.start_time, saleForm.end_time, saleForm.product)

  const handleCreateProduct = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      await createProduct(productForm)
      toast.success('Product created!')
      qc.invalidateQueries({ queryKey: ['products'] })
      setProductForm({ name: '', sku: '', description: '', price: '', stock_quantity: '' })
    } catch (err) {
      const data = err.response?.data
      setError(data ? Object.values(data).flat().join(' ') : 'Failed to create product.')
    } finally {
      setLoading(false)
    }
  }

  const handleCreateSale = async (e) => {
    e.preventDefault()
    if (overlap) {
      setError('This product already has an overlapping flash sale in that time window.')
      return
    }
    setLoading(true)
    try {
      await createFlashSale(saleForm)
      toast.success('Flash sale scheduled!')
      qc.invalidateQueries({ queryKey: ['products'] })
      setSaleForm({ product: '', sale_price: '', start_time: '', end_time: '', max_quantity_per_user: 1 })
    } catch (err) {
      const data = err.response?.data
      setError(data ? Object.values(data).flat().join(' ') : 'Failed to schedule flash sale.')
    } finally {
      setLoading(false)
    }
  }

  const handleDuplicateSale = (fs) => {
    const start = new Date(fs.end_time)
    const durationMs = Math.max(3600000, new Date(fs.end_time).getTime() - new Date(fs.start_time).getTime())
    const end = new Date(start.getTime() + durationMs)
    setSaleForm({
      product: fs.product_id,
      sale_price: fs.sale_price,
      start_time: toLocalDatetimeInput(start),
      end_time: toLocalDatetimeInput(end),
      max_quantity_per_user: fs.max_quantity_per_user,
    })
    setTab('flash-sale')
    toast.info('Flash sale duplicated into form — review window and schedule.')
  }

  const handleRestock = async (productId) => {
    setRestocking(productId)
    try {
      await restockProduct(productId, 10)
      toast.success('+10 stock added.')
      qc.invalidateQueries({ queryKey: ['products'] })
    } catch (err) {
      setError(err.response?.data?.message || err.response?.data?.detail || 'Failed to restock product.')
    } finally {
      setRestocking(null)
    }
  }

  return (
    <div className="min-h-screen bg-gray-950">
      <ErrorDialog message={error} onClose={() => setError(null)} />
      <div className="max-w-2xl mx-auto px-4 py-8">
        <div className="flex items-center gap-2 mb-6">
          <LayoutDashboard size={20} className="text-yellow-400" />
          <h1 className="text-white font-bold text-xl">Admin Panel</h1>
        </div>

        {/* Tabs */}
        <div className="flex gap-1 bg-gray-800 p-1 rounded-xl mb-6">
          {['product', 'flash-sale', 'restock'].map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`flex-1 py-2 rounded-lg text-sm font-semibold transition-colors ${
                tab === t ? 'bg-yellow-400 text-gray-900' : 'text-gray-400 hover:text-white'
              }`}
            >
              {t === 'product' ? 'Create Product' : t === 'flash-sale' ? 'Flash Sale' : 'Restock'}
            </button>
          ))}
        </div>

        {/* Create Product */}
        {tab === 'product' && (
          <form onSubmit={handleCreateProduct} className="bg-gray-800 border border-gray-700 rounded-2xl p-6 space-y-4">
            <div>
              <label className={labelCls}>Product Name</label>
              <input className={inputCls} required value={productForm.name}
                onChange={(e) => setProductForm({ ...productForm, name: e.target.value })} placeholder="Mechanical Keyboard" />
            </div>
            <div>
              <label className={labelCls}>SKU</label>
              <input className={inputCls} required value={productForm.sku}
                onChange={(e) => setProductForm({ ...productForm, sku: e.target.value })} placeholder="KB-001" />
            </div>
            <div>
              <label className={labelCls}>Description</label>
              <textarea className={inputCls} rows={2} value={productForm.description}
                onChange={(e) => setProductForm({ ...productForm, description: e.target.value })} placeholder="Optional" />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelCls}>Price ($)</label>
                <input className={inputCls} type="number" step="0.01" min="0" required value={productForm.price}
                  onChange={(e) => setProductForm({ ...productForm, price: e.target.value })} placeholder="99.99" />
              </div>
              <div>
                <label className={labelCls}>Stock Quantity</label>
                <input className={inputCls} type="number" min="0" required value={productForm.stock_quantity}
                  onChange={(e) => setProductForm({ ...productForm, stock_quantity: e.target.value })} placeholder="100" />
              </div>
            </div>
            <button type="submit" disabled={loading}
              className="w-full bg-yellow-400 hover:bg-yellow-300 disabled:opacity-50 text-gray-900 font-bold py-2.5 rounded-xl text-sm transition-colors">
              {loading ? 'Creating...' : 'Create Product'}
            </button>
          </form>
        )}

        {/* Flash Sale */}
        {tab === 'flash-sale' && (
          <div className="space-y-4">
            <form onSubmit={handleCreateSale} className="bg-gray-800 border border-gray-700 rounded-2xl p-6 space-y-4">
              <div>
                <label className={labelCls}>Product</label>
                <select className={inputCls} required value={saleForm.product}
                  onChange={(e) => setSaleForm({ ...saleForm, product: e.target.value })}>
                  <option value="">Select a product</option>
                  {(products || []).map((p) => (
                    <option key={p.id} value={p.id}>{p.name} ({p.sku}) — ${p.price}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className={labelCls}>Sale Price ($)</label>
                <input className={inputCls} type="number" step="0.01" min="0" required value={saleForm.sale_price}
                  onChange={(e) => setSaleForm({ ...saleForm, sale_price: e.target.value })} placeholder="79.99" />
                {discountPct !== null && discountPct > 0 && (
                  <p className="text-green-400 text-xs mt-1 tabular-nums">
                    {discountPct}% discount off ${selectedProduct.price}
                  </p>
                )}
                {discountPct !== null && discountPct <= 0 && (
                  <p className="text-red-400 text-xs mt-1">Sale price must be lower than regular price.</p>
                )}
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className={labelCls}>Start Time</label>
                  <input className={inputCls} type="datetime-local" required value={saleForm.start_time}
                    onChange={(e) => setSaleForm({ ...saleForm, start_time: e.target.value })} />
                </div>
                <div>
                  <label className={labelCls}>End Time</label>
                  <input className={inputCls} type="datetime-local" required value={saleForm.end_time}
                    onChange={(e) => setSaleForm({ ...saleForm, end_time: e.target.value })} />
                </div>
              </div>

              {overlap && (
                <div className="flex items-center gap-2 bg-orange-400/10 border border-orange-400/30 rounded-xl px-3 py-2">
                  <AlertTriangle size={14} className="text-orange-400 shrink-0" />
                  <p className="text-orange-400 text-xs">This product already has an active flash sale overlapping this window.</p>
                </div>
              )}

              <div>
                <label className={labelCls}>Max Qty Per User</label>
                <input className={inputCls} type="number" min="1" required value={saleForm.max_quantity_per_user}
                  onChange={(e) => setSaleForm({ ...saleForm, max_quantity_per_user: e.target.value })} />
              </div>

              <button type="submit" disabled={loading || overlap}
                className="w-full bg-yellow-400 hover:bg-yellow-300 disabled:opacity-50 text-gray-900 font-bold py-2.5 rounded-xl text-sm transition-colors">
                {loading ? 'Scheduling...' : 'Schedule Flash Sale'}
              </button>
            </form>

            {allFlashSales.length > 0 && (
              <div className="bg-gray-800 border border-gray-700 rounded-2xl p-6 space-y-3">
                <h2 className="text-white font-semibold text-sm">Active & Upcoming Sales</h2>
                {allFlashSales.map((fs) => (
                  <div key={fs.id} className="flex items-center justify-between gap-3 bg-gray-900 rounded-xl px-4 py-3">
                    <div className="min-w-0">
                      <p className="text-white text-sm font-semibold truncate">{fs.product_name}</p>
                      <p className="text-gray-400 text-xs tabular-nums">
                        ${fs.sale_price} · max {fs.max_quantity_per_user}/user · {new Date(fs.start_time).toLocaleString()} → {new Date(fs.end_time).toLocaleString()}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDuplicateSale(fs)}
                      className="flex items-center gap-1 shrink-0 bg-blue-500/10 hover:bg-blue-500/20 border border-blue-500/30 text-blue-400 text-xs font-semibold px-2.5 py-1.5 rounded-lg transition-colors"
                    >
                      <Copy size={12} /> Duplicate
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Restock */}
        {tab === 'restock' && (
          <div className="bg-gray-800 border border-gray-700 rounded-2xl p-6 space-y-3">
            <p className="text-gray-400 text-sm mb-2">Quick restock +10 units per product.</p>
            {(products || []).map((p) => (
              <div key={p.id} className="flex items-center justify-between bg-gray-900 rounded-xl px-4 py-3">
                <div>
                  <p className="text-white text-sm font-semibold">{p.name}</p>
                  <p className="text-gray-500 text-xs tabular-nums">Stock: {p.stock_quantity}</p>
                </div>
                <button
                  onClick={() => handleRestock(p.id)}
                  disabled={restocking === p.id}
                  className="flex items-center gap-1 bg-green-500/10 hover:bg-green-500/20 border border-green-500/30 text-green-400 text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors disabled:opacity-50"
                >
                  <Plus size={12} /> {restocking === p.id ? '...' : '+10'}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
