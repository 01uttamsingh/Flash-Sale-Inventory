import { useState, useEffect } from 'react'
import { Timer } from 'lucide-react'

function calcDiff(target) {
  const diff = Math.max(0, new Date(target) - Date.now())
  const h = Math.floor(diff / 3600000)
  const m = Math.floor((diff % 3600000) / 60000)
  const s = Math.floor((diff % 60000) / 1000)
  return { h, m, s, expired: diff === 0 }
}

const pad = (n) => String(n).padStart(2, '0')

export default function CountdownTimer({ endTime, startTime }) {
  const isPreSale = startTime && new Date(startTime) > Date.now()
  const target = isPreSale ? startTime : endTime
  const [time, setTime] = useState(() => calcDiff(target))

  useEffect(() => {
    const id = setInterval(() => setTime(calcDiff(target)), 1000)
    return () => clearInterval(id)
  }, [target])

  if (time.expired) {
    return isPreSale
      ? <span className="text-yellow-400 text-xs font-medium">Starting now</span>
      : <span className="text-red-400 text-xs font-medium">Ended</span>
  }

  return (
    <span className="flex items-center gap-1 text-xs font-mono font-semibold tabular-nums">
      <Timer size={12} className={isPreSale ? 'text-blue-400' : 'text-yellow-400'} />
      <span className={isPreSale ? 'text-blue-400' : 'text-yellow-400'}>
        {isPreSale ? 'Starts ' : ''}{pad(time.h)}:{pad(time.m)}:{pad(time.s)}
      </span>
    </span>
  )
}
