import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { LoadingScreen } from '../components/common/LoadingScreen'
import { useAuth } from '../hooks/useAuth'

export function PublicOnlyRoute() {
  const { isAuthenticated, isInitializing } = useAuth()
  const location = useLocation()

  if (isInitializing) {
    return <LoadingScreen />
  }

  if (isAuthenticated) {
    const fromLocation = location.state?.from
    const target =
      fromLocation?.pathname && fromLocation.pathname !== '/login'
        ? `${fromLocation.pathname}${fromLocation.search || ''}`
        : '/dashboard'
    return <Navigate to={target} replace />
  }

  return <Outlet />
}
