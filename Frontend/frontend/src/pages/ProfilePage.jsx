import { useQuery } from '@tanstack/react-query'
import { User, Mail, Calendar, ShieldCheck } from 'lucide-react'
import { getMe } from '../api/auth'

export default function ProfilePage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['me'],
    queryFn: () => getMe().then((r) => r.data),
  })

  if (isLoading)
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <div className="w-64 h-48 bg-gray-800 rounded-2xl animate-pulse" />
      </div>
    )

  if (error)
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <p className="text-red-400">Failed to load profile.</p>
      </div>
    )

  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center p-4">
      <div className="bg-gray-800 border border-gray-700 rounded-2xl w-full max-w-sm p-6 space-y-5">
        {/* Avatar */}
        <div className="flex flex-col items-center gap-2">
          <div className="w-16 h-16 rounded-full bg-yellow-400/20 border-2 border-yellow-400 flex items-center justify-center">
            <User size={28} className="text-yellow-400" />
          </div>
          <h1 className="text-white font-bold text-xl">{data.username}</h1>
          {data.is_staff && (
            <span className="flex items-center gap-1 text-xs text-yellow-400 bg-yellow-400/10 border border-yellow-400/30 px-2 py-0.5 rounded-full">
              <ShieldCheck size={12} /> Admin
            </span>
          )}
        </div>

        <div className="space-y-3 pt-2 border-t border-gray-700">
          <div className="flex items-center gap-3">
            <Mail size={16} className="text-gray-400 shrink-0" />
            <div>
              <p className="text-gray-400 text-xs">Email</p>
              <p className="text-white text-sm">{data.email}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Calendar size={16} className="text-gray-400 shrink-0" />
            <div>
              <p className="text-gray-400 text-xs">Member since</p>
              <p className="text-white text-sm">
                {new Date(data.date_joined).toLocaleDateString(undefined, {
                  year: 'numeric',
                  month: 'long',
                  day: 'numeric',
                })}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
