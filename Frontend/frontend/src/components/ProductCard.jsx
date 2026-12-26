import { ShoppingCart, Zap, Clock } from 'lucide-react'
import CountdownTimer from './CountdownTimer'

export default function ProductCard({ product, onBuy, userQuotaUsed = 0 }) {
  const activeSale = product.active_flash_sale
  const upcomingSale = !activeSale ? product.upcoming_flash_sale : null
  const sale = activeSale || upcomingSale
  const stock = product.stock_quantity
  const isAuthenticated = !!localStorage.getItem('access')
  const now = Date.now()

  const isPreSale = !!sale && new Date(sale.start_time).getTime() > now
  const isActiveSale = !!activeSale && !isPreSale
  const isSoldOut = stock === 0
  const isLowStock = stock > 0 && stock <= 5

  const quotaRemaining = isActiveSale
    ? Math.max(0, activeSale.max_quantity_per_user - userQuotaUsed)
    : null

  const stockBadge = () => {
    if (isSoldOut) return <span className="text-xs font-semibold text-red-400 tabular-nums">Sold Out</span>
    if (isLowStock) return <span className="text-xs font-semibold text-amber-400 tabular-nums">Only {stock} left</span>
    return <span className="text-xs font-semibold text-green-400 tabular-nums">In Stock: {stock}</span>
  }

  const canBuy = isAuthenticated && !isSoldOut && !isPreSale && (quotaRemaining === null || quotaRemaining > 0)

  const btnLabel = () => {
    if (!isAuthenticated) return 'Login to Buy'
    if (isSoldOut) return 'Sold Out'
    if (isPreSale) return 'Not Started'
    if (quotaRemaining === 0) return 'Limit Reached'
    return 'Buy Now'
  }

  return (
    <div className={`bg-gray-800 border rounded-xl p-4 flex flex-col gap-3 transition-colors ${
      isSoldOut ? 'border-gray-700 opacity-60' : 'border-gray-700 hover:border-gray-500'
    }`}>
      {/* Sale badge row */}
      {sale && (
        <div className="flex items-center justify-between">
          {isPreSale ? (
            <span className="flex items-center gap-1 text-xs bg-blue-400/10 text-blue-400 px-2 py-0.5 rounded-full font-semibold">
              <Clock size={10} /> UPCOMING
            </span>
          ) : (
            <span className="flex items-center gap-1 text-xs bg-yellow-400/10 text-yellow-400 px-2 py-0.5 rounded-full font-semibold">
              <Zap size={10} /> FLASH SALE
            </span>
          )}
          <CountdownTimer
            endTime={sale.end_time}
            startTime={isPreSale ? sale.start_time : null}
          />
        </div>
      )}

      <div>
        <h3 className="text-white font-semibold text-sm leading-tight">{product.name}</h3>
        <p className="text-gray-500 text-xs mt-0.5">{product.sku}</p>
      </div>

      <div className="flex items-end justify-between">
        <div>
          {isActiveSale ? (
            <div className="flex items-baseline gap-2">
              <span className="text-white font-bold text-lg tabular-nums">${activeSale.sale_price}</span>
              <span className="text-gray-500 text-sm line-through tabular-nums">${product.price}</span>
              <span className="text-xs text-yellow-400 font-semibold tabular-nums">
                {Math.round((1 - activeSale.sale_price / product.price) * 100)}% off
              </span>
            </div>
          ) : isPreSale ? (
            <div className="flex items-baseline gap-2">
              <span className="text-white font-bold text-lg tabular-nums">${product.price}</span>
              <span className="text-xs text-blue-400 font-semibold tabular-nums">
                Drops at ${sale.sale_price}
              </span>
            </div>
          ) : (
            <span className="text-white font-bold text-lg tabular-nums">${product.price}</span>
          )}
          <div className="mt-1 flex items-center gap-2 flex-wrap">
            {stockBadge()}
            {isActiveSale && quotaRemaining !== null && (
              <span className="text-xs text-gray-400 tabular-nums">
                Claimed: {userQuotaUsed}/{activeSale.max_quantity_per_user}
              </span>
            )}
          </div>
        </div>

        <button
          onClick={() => onBuy(product)}
          disabled={!canBuy}
          className="flex items-center gap-1.5 bg-yellow-400 hover:bg-yellow-300 disabled:bg-gray-600 disabled:cursor-not-allowed text-gray-900 text-xs font-bold px-3 py-2 rounded-lg transition-colors"
        >
          <ShoppingCart size={14} />
          {btnLabel()}
        </button>
      </div>
    </div>
  )
}
