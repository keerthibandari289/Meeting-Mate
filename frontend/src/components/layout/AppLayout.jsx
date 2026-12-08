import { useEffect, useMemo, useRef, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useNotifications } from '../../context/NotificationContext'
import { useAuth } from '../../hooks/useAuth'
import { useTranslation } from '../../hooks/useTranslation'
import { authService } from '../../services/authService'
import { MeetingAssistant } from '../assistant'
import { Sidebar } from './Sidebar'
import { TopNavbar } from './TopNavbar'

const ROUTE_TITLES = [
  { prefix: '/dashboard', titleKey: 'routes.dashboard' },
  { prefix: '/analytics', titleKey: 'routes.analytics' },
  { prefix: '/meetings/', titleKey: 'routes.meetingDetails' },
  { prefix: '/meetings', titleKey: 'routes.meetings' },
  { prefix: '/upload', titleKey: 'routes.upload' },
  { prefix: '/calendar', titleKey: 'routes.calendar' },
  { prefix: '/notifications', titleKey: 'routes.notifications' },
  { prefix: '/reminders', titleKey: 'routes.reminders' },
  { prefix: '/settings', titleKey: 'routes.settings' },
]

export function AppLayout() {
  const { user, logout, isAuthenticated } = useAuth()
  const { t } = useTranslation()
  const location = useLocation()
  const navigate = useNavigate()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const mainScrollRef = useRef(null)
  const { unreadCount, refreshUnreadCount } = useNotifications()
  const [backendStatus, setBackendStatus] = useState('checking')

  useEffect(() => {
    mainScrollRef.current?.scrollTo({ top: 0, behavior: 'auto' })
  }, [location.pathname])

  const pageTitle = useMemo(() => {
    const match = ROUTE_TITLES.find((item) => location.pathname.startsWith(item.prefix))
    return match ? t(match.titleKey) : t('common.appName')
  }, [location.pathname, t])

  useEffect(() => {
    let active = true

    async function loadHeaderStatus() {
      try {
        const health = await authService.getHealth()
        if (active) {
          setBackendStatus(health?.status === 'ok' ? 'ok' : 'error')
        }
      } catch {
        if (active) setBackendStatus('error')
      }

      if (isAuthenticated) {
        await refreshUnreadCount()
      }
    }

    loadHeaderStatus()
    return () => {
      active = false
    }
  }, [isAuthenticated, location.pathname, refreshUnreadCount])

  const handleLogout = () => {
    logout(null)
    navigate('/', { replace: true })
  }

  return (
    <div className="relative flex min-h-[100dvh] bg-[#060918] text-slate-100 lg:h-[100dvh] lg:overflow-hidden">
      {/* Subtle layered architectural grid & ambient radial glows */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden" aria-hidden="true">
        <div className="mm-grid-bg absolute inset-0 opacity-65" />
        <div className="absolute -top-36 start-1/4 h-[420px] w-[420px] rounded-full bg-indigo-600/16 blur-[135px]" />
        <div className="absolute top-1/3 -end-24 h-[360px] w-[360px] rounded-full bg-cyan-500/12 blur-[135px]" />
        <div className="absolute -bottom-32 start-1/3 h-[340px] w-[340px] rounded-full bg-violet-600/10 blur-[135px]" />
      </div>

      <Sidebar
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        user={user}
        isAuthenticated={isAuthenticated}
        unreadCount={unreadCount}
        onLogout={handleLogout}
      />

      <div className="relative z-10 flex min-w-0 flex-1 flex-col lg:h-full lg:overflow-hidden">
        <TopNavbar
          title={pageTitle}
          onOpenSidebar={() => setSidebarOpen(true)}
          unreadCount={unreadCount}
          backendStatus={backendStatus}
          user={user}
          isAuthenticated={isAuthenticated}
        />

        <main
          ref={mainScrollRef}
          data-app-scroll-container="true"
          className="flex-1 overflow-x-hidden p-4 sm:p-6 lg:overflow-y-auto lg:p-8"
        >
          <div key={location.pathname} className="mm-fade-up mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </div>

      <MeetingAssistant />
    </div>
  )
}
