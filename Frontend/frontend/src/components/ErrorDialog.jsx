import { X, AlertCircle } from 'lucide-react'

export default function ErrorDialog({ message, onClose }) {
  if (!message) return null
  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-[60] p-4">
      <div className="bg-gray-800 border border-red-500/40 rounded-2xl w-full max-w-sm p-6 shadow-xl">
        <div className="flex items-start gap-3">
          <AlertCircle size={22} className="text-red-400 shrink-0 mt-0.5" />
          <div className="flex-1">
            <h3 className="text-white font-bold text-base mb-1">Error</h3>
            <p className="text-gray-300 text-sm">{message}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-white shrink-0">
            <X size={18} />
          </button>
        </div>
        <button
          onClick={onClose}
          className="mt-4 w-full bg-red-500 hover:bg-red-400 text-white font-bold py-2 rounded-xl text-sm transition-colors"
        >
          Dismiss
        </button>
      </div>
    </div>
  )
}
