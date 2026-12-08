import { Link, NavLink, useLocation } from 'react-router-dom'
import {
  AlarmClock,
  BarChart3,
  Bell,
  CalendarDays,
  FileAudio,
  LayoutDashboard,
  LogIn,
  LogOut,
  Mic,
  Settings,
  X,
} from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { BrandLogo } from '../common/BrandLogo'

const NAV_ITEMS = [
  { to: '/dashboard', labelKey: 'nav.dashboard', icon: LayoutDashboard },
  { to: '/meetings', labelKey: 'nav.meetings', icon: FileAudio },
  { to: '/upload', labelKey: 'nav.upload', icon: Mic },
  { to: '/calendar', labelKey: 'nav.calendar', icon: CalendarDays },
  { to: '/analytics', labelKey: 'nav.analytics', icon: BarChart3 },
  { to: '/notifications', labelKey: 'nav.notifications', icon: Bell, showUnread: true },
  { to: '/reminders', labelKey: 'nav.reminders', icon: AlarmClock },
  { to: '/settings', labelKey: 'nav.settings', icon: Settings },
]

export function Sidebar({
  isOpen,
  onClose,
  user,
  isAuthenticated,
  unreadCount = 0,
  onLogout,
}) {
  const { t, uiLanguage } = useTranslation()
  const location = useLocation()
  const authed = isAuthenticated ?? Boolean(user?.id || user?.email)

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-30 bg-[#030511]/75 backdrop-blur-sm lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label={t('nav.primaryNavigation')}
        className={`fixed inset-y-0 start-0 z-40 flex h-[100dvh] w-68 shrink-0 flex-col overflow-hidden border-e border-white/[0.08] bg-[#080D22]/95 backdrop-blur-2xl transition-transform duration-200 ease-out lg:static lg:h-full lg:translate-x-0 ${
          isOpen ? 'translate-x-0' : 'max-lg:-translate-x-full max-lg:rtl:translate-x-full'
        }`}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-white/[0.08] px-5">
          <BrandLogo />
          <button
            type="button"
            onClick={onClose}
            aria-label={t('nav.closeMenu')}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-white/10 hover:text-white lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1.5 overflow-y-auto px-3.5 py-5">
          {NAV_ITEMS.map(({ to, labelKey, icon: Icon, showUnread }) => (
            <NavLink
              key={to}
              to={to}
              onClick={onClose}
              className={({ isActive }) =>
                `group relative flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all duration-150 ${
                  isActive
                    ? 'border border-indigo-400/30 bg-gradient-to-r from-indigo-500/20 via-blue-500/15 to-cyan-500/10 text-white shadow-sm shadow-indigo-500/10'
                    : 'border border-transparent text-slate-400 hover:bg-white/[0.05] hover:text-slate-100'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span
                      className="absolute start-0 top-2 bottom-2 w-1 rounded-full bg-gradient-to-b from-cyan-400 to-indigo-400"
                      aria-hidden="true"
                    />
                  )}
                  <span className="flex items-center gap-3">
                    <span
                      className={`flex h-8 w-8 items-center justify-center rounded-lg transition-colors ${
                        isActive
                          ? 'bg-indigo-500/25 text-cyan-300'
                          : 'bg-white/[0.04] text-slate-400 group-hover:bg-white/[0.08] group-hover:text-slate-200'
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    </span>
                    <span>{t(labelKey)}</span>
                  </span>
                  {showUnread && unreadCount > 0 && (
                    <span className="rounded-full bg-gradient-to-r from-rose-500 to-pink-500 px-2 py-0.5 text-[11px] font-bold text-white shadow-sm shadow-rose-500/40">
                      {unreadCount > 99
                        ? `${formatLocalizedNumber(99, uiLanguage)}+`
                        : formatLocalizedNumber(unreadCount, uiLanguage)}
                    </span>
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="shrink-0 border-t border-white/[0.08] p-3.5">
          {authed ? (
            <>
              <div className="mb-2.5 flex items-center gap-3 rounded-xl border border-white/[0.08] bg-white/[0.04] px-3 py-2.5">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 via-violet-500 to-cyan-400 text-xs font-bold text-white uppercase shadow-md shadow-indigo-500/25 ring-2 ring-white/15">
                  {(user?.name || user?.email || 'U').slice(0, 2)}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-white">
                    {user?.name || user?.email}
                  </p>
                  <p className="truncate text-xs text-slate-400">{user?.email || ''}</p>
                </div>
              </div>

              <button
                type="button"
                onClick={onLogout}
                className="flex w-full items-center gap-2.5 rounded-xl px-3.5 py-2.5 text-sm font-medium text-slate-400 transition-colors hover:bg-rose-500/15 hover:text-rose-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
              >
                <LogOut className="h-4 w-4 shrink-0 rtl:rotate-180" aria-hidden="true" />
                <span>{t('nav.signOut')}</span>
              </button>
            </>
          ) : (
            <Link
              to="/login"
              state={{ from: location }}
              onClick={onClose}
              data-testid="sidebar-login-button"
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-500/30 ring-1 ring-white/20 transition-all hover:from-indigo-400 hover:via-blue-400 hover:to-cyan-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
            >
              <LogIn className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{t('nav.loginButton')}</span>
            </Link>
          )}
        </div>
      </aside>
    </>
  )
}
