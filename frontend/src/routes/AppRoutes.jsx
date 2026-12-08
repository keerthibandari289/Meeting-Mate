import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { LoadingScreen } from '../components/common/LoadingScreen'
import { AppLayout } from '../components/layout/AppLayout'
import { useAuth } from '../hooks/useAuth'
import { ProtectedRoute } from './ProtectedRoute'
import { PublicOnlyRoute } from './PublicOnlyRoute'
import { RouteErrorBoundary } from './RouteErrorBoundary'

const Calendar = lazy(() => import('../pages/Calendar'))
const Dashboard = lazy(() => import('../pages/Dashboard'))
const ForgotPassword = lazy(() => import('../pages/ForgotPassword'))
const Login = lazy(() => import('../pages/Login'))
const MeetingDetails = lazy(() => import('../pages/MeetingDetails'))
const Meetings = lazy(() => import('../pages/Meetings'))
const Notifications = lazy(() => import('../pages/Notifications'))
const Register = lazy(() => import('../pages/Register'))
const ResetPassword = lazy(() => import('../pages/ResetPassword'))
const Settings = lazy(() => import('../pages/Settings'))
const UploadMeeting = lazy(() => import('../pages/UploadMeeting'))

function RootRedirect() {
  const { isAuthenticated, isInitializing } = useAuth()
  if (isInitializing) return null
  return <Navigate to={isAuthenticated ? '/dashboard' : '/login'} replace />
}

export function AppRoutes() {
  return (
    <RouteErrorBoundary>
      <Suspense fallback={<LoadingScreen messageKey="routes.loadingPage" />}>
        <Routes>
          <Route path="/" element={<RootRedirect />} />

          <Route element={<PublicOnlyRoute />}>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
          </Route>

          <Route element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/meetings" element={<Meetings />} />
              <Route path="/meetings/:id" element={<MeetingDetails />} />
              <Route path="/upload" element={<UploadMeeting />} />
              <Route path="/calendar" element={<Calendar />} />
              <Route path="/notifications" element={<Notifications />} />
              <Route path="/settings" element={<Settings />} />
            </Route>
          </Route>

          <Route path="*" element={<RootRedirect />} />
        </Routes>
      </Suspense>
    </RouteErrorBoundary>
  )
}
