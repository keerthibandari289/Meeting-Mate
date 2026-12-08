import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bell, Globe, Menu } from 'lucide-react'
import { useLanguage } from '../../context/LanguageContext'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { StatusBadge } from '../common/StatusBadge'

export function TopNavbar({
  title,
  onOpenSidebar,
  unreadCount = 0,
  backendStatus = 'checking',
  user,
  isAuthenticated,
}) {
  const { languages, preferredLanguage, uiLanguage, isUpdatingLanguage, updatePreferredLanguage, t } =
    useLanguage()
  const [langError, setLangError] = useState(null)
  const authed = isAuthenticated ?? Boolean(user?.id || user?.email)

  const handleLanguageChange = async (event) => {
    const nextCode = event.target.value
    setLangError(null)
    try {
      await updatePreferredLanguage(nextCode)
    } catch {
      setLangError(t('topbar.languageUpdateFailed'))
    }
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-white/[0.08] bg-[#070B1E]/80 px-4 backdrop-blur-xl sm:px-6 lg:static">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenSidebar}
          aria-label={t('nav.openMenu')}
          className="rounded-xl border border-white/10 bg-white/[0.04] p-2 text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="flex min-w-0 items-center gap-2.5">
          <span
            className="hidden h-5 w-1 rounded-full bg-gradient-to-b from-cyan-400 to-indigo-500 sm:block"
            aria-hidden="true"
          />
          <h1 className="truncate font-display text-lg font-semibold tracking-tight text-white">
            {title}
          </h1>
        </div>
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3">
        <div className="hidden md:block">
          {backendStatus === 'ok' ? (
            <StatusBadge tone="green" dot>
              {t('topbar.apiConnected')}
            </StatusBadge>
          ) : backendStatus === 'error' ? (
            <StatusBadge tone="red" dot>
              {t('topbar.apiOffline')}
            </StatusBadge>
          ) : (
            <StatusBadge tone="slate" dot>
              {t('topbar.checkingApi')}
            </StatusBadge>
          )}
        </div>

        <div className="relative flex items-center">
          <label htmlFor="navbar-preferred-language" className="sr-only">
            {t('topbar.preferredLanguage')}
          </label>
          <Globe
            className="pointer-events-none absolute start-2.5 h-3.5 w-3.5 text-cyan-400"
            aria-hidden="true"
          />
          <select
            id="navbar-preferred-language"
            name="preferred_language"
            aria-label={t('topbar.preferredLanguage')}
            title={langError || t('topbar.preferredLanguageTooltip')}
            value={preferredLanguage}
            disabled={isUpdatingLanguage || languages.length === 0}
            onChange={handleLanguageChange}
            className="h-9 rounded-xl border border-white/12 bg-white/[0.05] ps-8 pe-7 text-xs font-medium text-slate-200 transition-colors hover:border-white/25 hover:bg-white/[0.08] focus:border-cyan-400/70 focus:bg-[#0B1228] focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-60"
          >
            {languages.length === 0 ? (
              <option value={preferredLanguage} className="bg-[#0B1228] text-slate-100">
                {preferredLanguage.toUpperCase()}
              </option>
            ) : (
              languages.map((lang) => (
                <option key={lang.code} value={lang.code} className="bg-[#0B1228] text-slate-100">
                  {lang.name}
                </option>
              ))
            )}
          </select>
        </div>

        <Link
          to="/notifications"
          aria-label={t('topbar.notificationsAria', { count: unreadCount })}
          title={
            unreadCount > 0
              ? t('topbar.notificationsTitle', { count: unreadCount })
              : t('topbar.notificationsEmptyTitle')
          }
          className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-white/12 bg-white/[0.05] text-slate-300 transition-all hover:border-cyan-400/40 hover:bg-white/[0.1] hover:text-cyan-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
        >
          <Bell className="h-4 w-4" />
          {unreadCount > 0 && (
            <span className="absolute -end-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-gradient-to-r from-rose-500 to-pink-500 px-1 text-[10px] font-bold text-white shadow-sm shadow-rose-500/50">
              {unreadCount > 99
                ? `${formatLocalizedNumber(99, uiLanguage)}+`
                : formatLocalizedNumber(unreadCount, uiLanguage)}
            </span>
          )}
        </Link>

        {authed && (
          <Link
            to="/settings"
            className="hidden items-center gap-2 rounded-xl border border-white/12 bg-white/[0.05] px-2.5 py-1.5 text-xs font-medium text-slate-200 transition-all hover:border-indigo-400/40 hover:bg-white/[0.09] sm:flex"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-cyan-400 text-[11px] font-bold text-white uppercase">
              {(user?.name || user?.email || 'U').slice(0, 1)}
            </span>
            <span className="max-w-28 truncate">{user?.name || user?.email}</span>
          </Link>
        )}
      </div>
    </header>
  )
}
