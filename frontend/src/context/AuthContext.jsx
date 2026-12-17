import { createContext, useContext, useState } from 'react'
import {
  authenticateLocalAccount,
  clearActiveSession,
  readActiveSession,
  registerLocalAccount,
  updateStoredUserProfile,
} from '../utils/authStorage.js'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  // Restore only an explicitly authenticated session; never auto-login a default user.
  const [user, setUser] = useState(() => readActiveSession())
  const isAuthenticated = Boolean(user && user.email)

  // FastAPI backend currently exposes 3D generation/system endpoints only (no auth routes).
  const hasBackendAuth = false

  const login = async ({ email, password, rememberMe = false }) => {
    const result = await authenticateLocalAccount({ email, password, rememberMe })
    if (!result.success) {
      return result
    }
    setUser(result.user)
    return { success: true, user: result.user }
  }

  const signup = async ({ fullName, email, password, rememberMe = false }) => {
    const result = await registerLocalAccount({ fullName, email, password, rememberMe })
    if (!result.success) {
      return result
    }
    setUser(result.user)
    return { success: true, user: result.user }
  }

  const logout = () => {
    clearActiveSession()
    setUser(null)
  }

  const updateProfile = (data) => {
    setUser((prev) => {
      if (!prev) return null
      return updateStoredUserProfile(prev, data) || prev
    })
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated,
        hasBackendAuth,
        login,
        signup,
        logout,
        updateProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
