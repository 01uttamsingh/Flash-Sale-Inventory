import { useEffect, useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { RefreshCw, Zap, Clock } from 'lucide-react'
import { getProducts } from '../api/products'
import { getOrders } from '../api/orders'
import ProductCard from '../components/ProductCard'
import CheckoutModal from '../components/CheckoutModal'
import CountdownTimer from '../components/CountdownTimer'
import TelemetryStrip, { useTelemetry } from '../components/TelemetryStrip'
import { useSSE } from '../hooks/useSSE'
import { useAuth } from '../context/AuthContext'

export default function HomePage() {
  const [selectedProduct, setSelectedProduct] = useState(null)
  const { counts, stockHistory, record, recordStock } = useTelemetry()
  const { isAuthenticated } = useAuth()
  const qc = useQueryClient()

  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey: ['products'],
    queryFn: () => getProducts().then((r) => r.data),
    refetchInterval: 10000,
  })

  const { data: ordersData } = useQuery({
    queryKey: ['orders'],
    queryFn: () => getOrders().then((r) => r.data),
    enabled: isAuthenticated,
    staleTime: 10000,
  })

  useSSE({
    onEvent: (type) => {
      if (type === 'stock_updated' || type === 'flash_sale_changed') {
        qc.invalidateQueries({ queryKey: ['products'] })
      } else if (type === 'order_cancelled') {
        qc.invalidateQueries({ queryKey: ['products'] })
        qc.invalidateQueries({ queryKey: ['orders'] })
      }
    },
    onPollFallback: () => qc.invalidateQueries({ queryKey: ['products'] }),
    pollInterval: 10000,
  })

  const products = data || []

  useEffect(() => {
    if (products.length > 0) {
      const totalStock = products.reduce((sum, p) => sum + (p.stock_quantity || 0), 0)
      recordStock(totalStock)
    }
  }, [products, recordStock])

  const quotaByFlashSale = useMemo(() => {
    const map = {}
    for (const order of ordersData || []) {
      if (order.flash_sale && (order.status === 'CONFIRMED' || order.status === 'PENDING')) {
        map[order.flash_sale] = (map[order.flash_sale] || 0) + (order.quantity || 0)
      }
    }
    return map
  }, [ordersData])

  const liveProducts = products.filter((p) => p.active_flash_sale)
  const upcomingProducts = products.filter((p) => !p.active_flash_sale && p.upcoming_flash_sale)
  const heroSale = liveProducts[0]
  const upcomingHero = !heroSale ? upcomingProducts[0] : null

  return (
    <div className="min-h-screen bg-gray-950">
      <TelemetryStrip counts={counts} stockHistory={stockHistory} />

      {/* Live Flash Sale Hero Banner */}
      {heroSale && (
        <div className="bg-gradient-to-r from-yellow-500/20 via-orange-500/10 to-transparent border-b border-yellow-500/20">
          <div className="max-w-7xl mx-auto px-4 py-8">
            <div className="flex items-center gap-2 mb-2">
              <Zap size={18} className="text-yellow-400" />
              <span className="text-yellow-400 font-bold text-sm uppercase tracking-widest">Flash Sale Live</span>
            </div>
            <h1 className="text-white text-2xl font-bold mb-1">{heroSale.name}</h1>
            <div className="flex items-center gap-4 flex-wrap">
              <div className="flex items-baseline gap-2">
                <span className="text-yellow-400 text-3xl font-bold tabular-nums">${heroSale.active_flash_sale.sale_price}</span>
                <span className="text-gray-500 text-lg line-through tabular-nums">${heroSale.price}</span>
              </div>
              <div className="flex items-center gap-1 text-gray-300 text-sm">
                Ends in <CountdownTimer endTime={heroSale.active_flash_sale.end_time} />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Pre-Sale Hero Banner */}
      {upcomingHero && (
        <div className="bg-gradient-to-r from-blue-500/20 via-indigo-500/10 to-transparent border-b border-blue-500/20">
          <div className="max-w-7xl mx-auto px-4 py-8">
            <div className="flex items-center gap-2 mb-2">
              <Clock size={18} className="text-blue-400" />
              <span className="text-blue-400 font-bold text-sm uppercase tracking-widest">Upcoming Flash Sale</span>
            </div>
            <h1 className="text-white text-2xl font-bold mb-1">{upcomingHero.name}</h1>
            <div className="flex items-center gap-4 flex-wrap">
              <div className="flex items-baseline gap-2">
                <span className="text-blue-400 text-3xl font-bold tabular-nums">${upcomingHero.upcoming_flash_sale.sale_price}</span>
                <span className="text-gray-500 text-lg line-through tabular-nums">${upcomingHero.price}</span>
              </div>
              <div className="flex items-center gap-1 text-gray-300 text-sm">
                <CountdownTimer
                  endTime={upcomingHero.upcoming_flash_sale.end_time}
                  startTime={upcomingHero.upcoming_flash_sale.start_time}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="max-w-7xl mx-auto px-4 py-8">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-white font-bold text-xl">Products</h2>
          <button
            onClick={() => refetch()}
            disabled={isFetching}
            className="flex items-center gap-1.5 text-gray-400 hover:text-white text-sm disabled:opacity-50"
          >
            <RefreshCw size={14} className={isFetching ? 'animate-spin' : ''} />
            Refresh Stock
          </button>
        </div>

        {isLoading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="bg-gray-800 rounded-xl h-48 animate-pulse" />
            ))}
          </div>
        ) : products.length === 0 ? (
          <p className="text-gray-500 text-center py-16">No products available.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {products.map((product) => {
              const saleId = product.active_flash_sale?.id
              const userQuotaUsed = saleId ? quotaByFlashSale[saleId] || 0 : 0
              return (
                <ProductCard
                  key={product.id}
                  product={product}
                  onBuy={setSelectedProduct}
                  userQuotaUsed={userQuotaUsed}
                />
              )
            })}
          </div>
        )}
      </div>

      {selectedProduct && (
        <CheckoutModal
          product={selectedProduct}
          onClose={() => setSelectedProduct(null)}
          onTelemetry={record}
        />
      )}
    </div>
  )
}
