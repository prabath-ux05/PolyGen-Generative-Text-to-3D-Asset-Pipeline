import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext.jsx'
import Landing from '../../pages/Landing/Landing.jsx'

/**
 * Blocks unauthenticated visitors from private workspace routes and redirects to /login.
 */
export function ProtectedRoute({ children }) {
  const { isAuthenticated, user } = useAuth()
  const location = useLocation()

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  return children
}

/**
 * Redirects already-authenticated users away from /login or /signup into /dashboard.
 */
export function PublicOnlyRoute({ children }) {
  const { isAuthenticated, user } = useAuth()

  if (isAuthenticated && user) {
    return <Navigate to="/dashboard" replace />
  }

  return children
}

/**
 * Displays the public Welcome page at "/" for visitors, or sends logged-in users to /dashboard.
 */
export function HomeRoute() {
  const { isAuthenticated, user } = useAuth()

  if (isAuthenticated && user) {
    return <Navigate to="/dashboard" replace />
  }

  return <Landing />
}
