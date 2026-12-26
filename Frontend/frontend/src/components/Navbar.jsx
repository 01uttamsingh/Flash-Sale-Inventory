import { Link, useNavigate } from 'react-router-dom'
import { Zap, ShoppingBag, LayoutDashboard, LogOut, LogIn, UserCircle, Activity } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export default function Navbar() {
  const { logout, isAuthenticated } = useAuth()
  const navigate = useNavigate()
  const username = localStorage.getItem('username')
  const isAdmin = localStorage.getItem('is_staff') === 'true'

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <nav className="bg-gray-900 border-b border-gray-800 sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 h-14 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2 text-white font-bold text-lg">
          <Zap size={20} className="text-yellow-400" />
          FlashSale
        </Link>

        <div className="flex items-center gap-4">
          <Link
            to="/benchmarks"
            className="flex items-center gap-1 text-gray-300 hover:text-white text-sm"
          >
            <Activity size={16} />
            Benchmarks
          </Link>
          {isAuthenticated ? (
            <>
              <Link
                to="/orders"
                className="flex items-center gap-1 text-gray-300 hover:text-white text-sm"
              >
                <ShoppingBag size={16} />
                Orders
              </Link>
              {isAdmin && (
                <Link
                  to="/admin"
                  className="flex items-center gap-1 text-gray-300 hover:text-white text-sm"
                >
                  <LayoutDashboard size={16} />
                  Admin
                </Link>
              )}
              {username && (
                <Link
                  to="/profile"
                  className="flex items-center gap-1 text-gray-300 hover:text-white text-sm"
                >
                  <UserCircle size={16} />
                  {username}
                </Link>
              )}
              <button
                onClick={handleLogout}
                className="flex items-center gap-1 text-gray-400 hover:text-red-400 text-sm"
              >
                <LogOut size={16} />
                Logout
              </button>
            </>
          ) : (
            <Link
              to="/login"
              className="flex items-center gap-1 text-gray-300 hover:text-white text-sm"
            >
              <LogIn size={16} />
              Login
            </Link>
          )}
        </div>
      </div>
    </nav>
  )
}
