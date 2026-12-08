import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { LoadingScreen } from '../components/common/LoadingScreen'
import { AppLayout } from '../components/layout/AppLayout'
import { ProtectedRoute } from './ProtectedRoute'
import { PublicOnlyRoute } from './PublicOnlyRoute'
import { RouteErrorBoundary } from './RouteErrorBoundary'

const Analytics = lazy(() => import('../pages/Analytics'))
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

export function AppRoutes() {
  return (
    <RouteErrorBoundary>
      <Suspense fallback={<LoadingScreen messageKey="routes.loadingPage" />}>
        <Routes>
          <Route element={<PublicOnlyRoute />}>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
          </Route>

          {/* Publicly viewable workspace routes (zero private data when unauthenticated; real user data when signed in) */}
          <Route element={<AppLayout />}>
            <Route path="/" element={<Dashboard />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/meetings" element={<Meetings />} />
            <Route path="/upload" element={<UploadMeeting />} />
            <Route path="/calendar" element={<Calendar />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/notifications" element={<Notifications />} />
            <Route path="/reminders" element={<Notifications initialSection="reminders" />} />
            <Route path="/settings" element={<Settings />} />

            {/* Protected meeting detail route requiring authentication to access specific records */}
            <Route element={<ProtectedRoute />}>
              <Route path="/meetings/:id" element={<MeetingDetails />} />
            </Route>
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </RouteErrorBoundary>
  )
}
