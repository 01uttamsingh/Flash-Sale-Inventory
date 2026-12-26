import { createContext, useContext, useState } from 'react'
import { login as apiLogin } from '../api/auth'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const stored = localStorage.getItem('user')
    return stored ? JSON.parse(stored) : null
  })

  const login = async (credentials) => {
    const { data } = await apiLogin(credentials)
    localStorage.setItem('access', data.access)
    localStorage.setItem('refresh', data.refresh)
    // Decode username from JWT payload
    const payload = JSON.parse(atob(data.access.split('.')[1]))
    const userData = { id: payload.user_id }
    localStorage.setItem('user', JSON.stringify(userData))
    setUser(userData)
    return data
  }

  const logout = () => {
    localStorage.removeItem('access')
    localStorage.removeItem('refresh')
    localStorage.removeItem('user')
    localStorage.removeItem('username')
    setUser(null)
  }

  const isAuthenticated = !!localStorage.getItem('access')

  return (
    <AuthContext.Provider value={{ user, login, logout, isAuthenticated }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
