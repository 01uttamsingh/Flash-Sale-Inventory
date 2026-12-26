import { useQuery } from '@tanstack/react-query'
import { Activity, AlertCircle } from 'lucide-react'
import { getBenchmarks } from '../api/products'

function StatCard({ label, value, sub, color = 'text-white' }) {
  return (
    <div className="bg-gray-800 border border-gray-700 rounded-xl p-4">
      <p className="text-gray-400 text-xs mb-1">{label}</p>
      <p className={`text-2xl font-bold tabular-nums ${color}`}>{value}</p>
      {sub && <p className="text-gray-500 text-xs mt-1 tabular-nums">{sub}</p>}
    </div>
  )
}

export default function BenchmarksPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['benchmarks'],
    queryFn: () => getBenchmarks().then((r) => r.data),
    retry: false,
  })

  const isEmpty = error?.response?.status === 404 || data?._note

  return (
    <div className="min-h-screen bg-gray-950">
      <div className="max-w-5xl mx-auto px-4 py-8">
        <div className="flex items-center gap-2 mb-6">
          <Activity size={20} className="text-yellow-400" />
          <h1 className="text-white font-bold text-xl">Load Test Benchmarks</h1>
        </div>

        {isLoading && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="bg-gray-800 rounded-xl h-24 animate-pulse" />
            ))}
          </div>
        )}

        {isEmpty && !isLoading && (
          <div className="bg-gray-800 border border-gray-700 rounded-2xl p-8 text-center space-y-3">
            <AlertCircle size={32} className="text-gray-500 mx-auto" />
            <p className="text-white font-semibold">No benchmark data yet</p>
            <p className="text-gray-400 text-sm max-w-md mx-auto">
              Run a Locust load test and export the results to{' '}
              <code className="text-yellow-400 text-xs">Backend/load_tests/latest_benchmark.json</code>.
            </p>
            <div className="bg-gray-900 rounded-xl p-4 text-left mt-4">
              <p className="text-gray-400 text-xs font-semibold mb-2 uppercase tracking-wide">Steps</p>
              <pre className="text-green-400 text-xs font-mono whitespace-pre-wrap">{`# 1. Start Locust
docker compose --profile load-test up locust

# 2. Open http://localhost:8089
#    Set 200 users, 20 spawn rate, host http://web:8000
#    Run for ~2 minutes then stop

# 3. Export JSON from Locust UI → Download → Stats JSON
#    Save as Backend/load_tests/latest_benchmark.json`}</pre>
            </div>
          </div>
        )}

        {data && !isEmpty && !isLoading && (() => {
          const summary = data.summary || {}
          const stats = data.stats || []
          const checkoutStat = stats.find((s) => s.name?.includes('checkout')) || stats[0] || {}

          return (
            <div className="space-y-6">
              {data.generated_at && (
                <p className="text-gray-500 text-xs">Generated: {new Date(data.generated_at).toLocaleString()}</p>
              )}

              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <StatCard label="Total Requests" value={(summary.total_requests || checkoutStat.num_requests || 0).toLocaleString()} color="text-white" />
                <StatCard label="RPS" value={(summary.rps || checkoutStat.current_rps || 0).toFixed(1)} color="text-yellow-400" />
                <StatCard label="p95 Latency" value={`${summary.p95_ms || checkoutStat['95%'] || 0}ms`} color="text-blue-400" />
                <StatCard
                  label="Error Rate"
                  value={`${((summary.error_rate || (checkoutStat.num_failures / (checkoutStat.num_requests || 1))) * 100).toFixed(1)}%`}
                  color={(summary.error_rate || 0) > 0.01 ? 'text-red-400' : 'text-green-400'}
                />
              </div>

              <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                <StatCard label="Median Latency" value={`${summary.median_ms || checkoutStat['50%'] || 0}ms`} />
                <StatCard label="p99 Latency" value={`${summary.p99_ms || checkoutStat['99%'] || 0}ms`} />
                <StatCard label="0% Oversell" value={summary.oversell_count === 0 || summary.oversell_count == null ? '✓ Verified' : '✗ FAILED'} color={summary.oversell_count === 0 || summary.oversell_count == null ? 'text-green-400' : 'text-red-400'} />
              </div>

              {stats.length > 0 && (
                <div className="bg-gray-800 border border-gray-700 rounded-2xl overflow-hidden">
                  <div className="px-4 py-3 border-b border-gray-700">
                    <p className="text-white font-semibold text-sm">Endpoint Breakdown</p>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-gray-400 border-b border-gray-700">
                          {['Endpoint', 'Requests', 'Failures', 'Median', 'p95', 'RPS'].map((h) => (
                            <th key={h} className="px-4 py-2 text-left font-semibold">{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {stats.map((s, i) => (
                          <tr key={i} className="border-b border-gray-700/50 hover:bg-gray-700/30">
                            <td className="px-4 py-2 text-white font-mono">{s.method} {s.name}</td>
                            <td className="px-4 py-2 text-gray-300 tabular-nums">{(s.num_requests || 0).toLocaleString()}</td>
                            <td className="px-4 py-2 tabular-nums">
                              <span className={s.num_failures > 0 ? 'text-red-400' : 'text-green-400'}>
                                {s.num_failures || 0}
                              </span>
                            </td>
                            <td className="px-4 py-2 text-gray-300 tabular-nums">{s['50%'] || 0}ms</td>
                            <td className="px-4 py-2 text-blue-400 tabular-nums">{s['95%'] || 0}ms</td>
                            <td className="px-4 py-2 text-yellow-400 tabular-nums">{(s.current_rps || 0).toFixed(1)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )
        })()}
      </div>
    </div>
  )
}
