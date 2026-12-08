import { useEffect, useMemo, useState } from 'react'
import { AlertCircle, CheckCircle2, Clock, Globe, Info } from 'lucide-react'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { StatusBadge } from '../components/common/StatusBadge'
import { SearchableLanguageSelect } from '../components/language/SearchableLanguageSelect'
import { AccountSecurityCard } from '../components/settings/AccountSecurityCard'
import { useLanguage } from '../context/LanguageContext'
import { useAuth } from '../hooks/useAuth'
import { languageService } from '../services/languageService'
import { getSupportedTimezones } from '../utils/calendarUtils'
import { parseApiError } from '../utils/errorUtils'

export default function Settings() {
  const { user, isAuthenticated, syncUser } = useAuth()
  const {
    languages,
    languagesLoading,
    languagesError,
    reloadLanguages,
    preferredLanguage,
    currentLanguageName,
    updatePreferredLanguage,
    t,
  } = useLanguage()

  const userTimezone = user?.timezone || 'UTC'
  const timezoneOptions = useMemo(() => getSupportedTimezones(userTimezone), [userTimezone])

  const [selectedLanguage, setSelectedLanguage] = useState(preferredLanguage || 'en')
  const [selectedTimezone, setSelectedTimezone] = useState(userTimezone)
  const [loadingPref, setLoadingPref] = useState(true)
  const [saving, setSaving] = useState(false)
  const [savingTimezone, setSavingTimezone] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [timezoneError, setTimezoneError] = useState('')
  const [timezoneSuccess, setTimezoneSuccess] = useState('')

  useEffect(() => {
    let active = true
    async function loadSavedPreference() {
      if (!user?.id) {
        if (active) setLoadingPref(false)
        return
      }
      setLoadingPref(true)
      setErrorMessage('')
      try {
        const res = await languageService.getUserLanguage(user.id)
        if (active && res?.preferred_language) {
          setSelectedLanguage(res.preferred_language)
        }
      } catch (err) {
        if (active) {
          setErrorMessage(parseApiError(err, 'settings.loadError').message)
        }
      } finally {
        if (active) setLoadingPref(false)
      }
    }

    loadSavedPreference()
    return () => {
      active = false
    }
  }, [user?.id])

  useEffect(() => {
    setSelectedLanguage(preferredLanguage || 'en')
  }, [preferredLanguage])

  useEffect(() => {
    setSelectedTimezone(userTimezone)
  }, [userTimezone])

  const handleSavePreference = async (event) => {
    event.preventDefault()
    if (!isAuthenticated) {
      setSuccessMessage('')
      setErrorMessage(t('settings.loginRequired'))
      return
    }
    if (!user?.id || !selectedLanguage) return

    setErrorMessage('')
    setSuccessMessage('')

    const isSupported = languages.some((lang) => lang.code === selectedLanguage)
    if (!isSupported) {
      setErrorMessage(t('settings.unsupportedCode', { code: selectedLanguage }))
      return
    }

    setSaving(true)
    try {
      await updatePreferredLanguage(selectedLanguage)
      const matchedName =
        languages.find((l) => l.code === selectedLanguage)?.name || selectedLanguage.toUpperCase()
      setSuccessMessage(
        t('settings.saveSuccess', {
          name: matchedName,
          code: selectedLanguage.toUpperCase(),
        })
      )
    } catch (err) {
      setErrorMessage(parseApiError(err, 'settings.saveError').message)
    } finally {
      setSaving(false)
    }
  }

  const handleSaveTimezone = async (event) => {
    event.preventDefault()
    if (!isAuthenticated) {
      setTimezoneSuccess('')
      setTimezoneError(t('settings.loginRequired'))
      return
    }
    if (!user?.id || !selectedTimezone || selectedTimezone === userTimezone) return

    setTimezoneError('')
    setTimezoneSuccess('')
    setSavingTimezone(true)
    try {
      const updatedUser = await languageService.updateUserTimezone(user.id, selectedTimezone)
      if (updatedUser) {
        syncUser(updatedUser)
      }
      setTimezoneSuccess(t('calendar.timezoneUpdated', { timezone: selectedTimezone }))
    } catch (err) {
      setTimezoneError(parseApiError(err, 'calendar.timezoneError').message)
    } finally {
      setSavingTimezone(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h2 className="font-display text-2xl font-bold tracking-tight text-white">
          {t('settings.title')}
        </h2>
        <p className="mt-1 text-sm text-slate-400">
          {t('settings.subtitle')}
        </p>
      </div>

      {/* Profile Overview Card */}
      <Card variant="featured" className="bg-gradient-to-r from-[#11193F]/90 to-[#0C1836]/90">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-4">
            <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 via-violet-500 to-cyan-400 font-display text-lg font-bold text-white uppercase shadow-lg shadow-indigo-500/30 ring-2 ring-white/20">
              {isAuthenticated ? (user?.name || user?.email || 'U').slice(0, 2) : 'G'}
            </div>
            <div className="min-w-0">
              <p className="font-display text-base font-bold text-white">
                {isAuthenticated ? (user?.name || user?.email) : t('settings.guestProfileTitle')}
              </p>
              <p className="truncate text-xs text-slate-400">
                {isAuthenticated ? (user?.email || '') : t('settings.guestProfileSubtitle')}
              </p>
              {isAuthenticated && (
                <p className="mt-1 text-xs text-slate-300">
                  {t('settings.profileDescription', {
                    name: user?.name || '',
                    email: user?.email || '',
                  })}
                </p>
              )}
            </div>
          </div>

          <StatusBadge tone="blue" dot className="shrink-0 self-start sm:self-center">
            {t('settings.currentBadge', { language: currentLanguageName })}
          </StatusBadge>
        </div>
      </Card>

      {/* Language Preference Card */}
      <Card>
        <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
              <Globe className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h3 className="font-display text-base font-semibold text-white">
                {t('settings.cardTitle')}
              </h3>
              <p className="mt-0.5 text-xs text-slate-400">
                {t('settings.cardSubtitle')}
              </p>
            </div>
          </div>

          <StatusBadge tone="blue">
            {t('settings.currentBadge', { language: currentLanguageName })}
          </StatusBadge>
        </div>

        <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-white/[0.08] bg-[#080E23]/75 px-3.5 py-3 text-xs text-slate-300">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden="true" />
          <span>
            {t('settings.infoText', { id: user?.id ?? '' })}
          </span>
        </div>

        {errorMessage && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{errorMessage}</span>
          </div>
        )}

        {successMessage && (
          <div
            role="status"
            className="mb-4 flex items-start gap-2.5 rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-3.5 py-3 text-xs font-medium text-emerald-200"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
            <span>{successMessage}</span>
          </div>
        )}

        <form onSubmit={handleSavePreference} className="space-y-5">
          <SearchableLanguageSelect
            id="settings-preferred-language"
            label={t('settings.defaultLanguageLabel')}
            languages={languages}
            value={selectedLanguage}
            loading={languagesLoading || loadingPref}
            disabled={saving}
            error={languagesError}
            onRetry={reloadLanguages}
            onChange={(code) => {
              setSelectedLanguage(code)
              setSuccessMessage('')
              setErrorMessage('')
            }}
          />

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.08] pt-4">
            <p className="text-xs text-slate-400">
              {t('settings.accountTimezone')}{' '}
              <strong className="text-slate-200">{userTimezone}</strong>
            </p>
            <Button
              type="submit"
              loading={saving}
              disabled={
                isAuthenticated &&
                (saving ||
                  loadingPref ||
                  languages.length === 0 ||
                  selectedLanguage === preferredLanguage)
              }
            >
              {t('settings.saveButton')}
            </Button>
          </div>
        </form>
      </Card>

      {/* Timezone Preference Card */}
      <Card>
        <div className="mb-5 flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-indigo-400/30 bg-indigo-500/15 text-indigo-300">
            <Clock className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h3 className="font-display text-base font-semibold text-white">
              {t('calendar.timezoneLabel')}
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              {t('settings.accountTimezone')}{' '}
              <strong className="text-slate-200">{userTimezone}</strong>
            </p>
          </div>
        </div>

        {timezoneError && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{timezoneError}</span>
          </div>
        )}

        {timezoneSuccess && (
          <div
            role="status"
            className="mb-4 flex items-start gap-2.5 rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-3.5 py-3 text-xs font-medium text-emerald-200"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
            <span>{timezoneSuccess}</span>
          </div>
        )}

        <form onSubmit={handleSaveTimezone} className="space-y-4">
          <div className="space-y-1.5">
            <label
              htmlFor="settings-user-timezone"
              className="block text-xs font-semibold uppercase tracking-wide text-slate-300"
            >
              {t('calendar.modal.timezoneLabel')}
            </label>
            <select
              id="settings-user-timezone"
              value={selectedTimezone}
              disabled={savingTimezone}
              onChange={(e) => {
                setSelectedTimezone(e.target.value)
                setTimezoneSuccess('')
                setTimezoneError('')
              }}
              className="h-10 w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-60"
            >
              {timezoneOptions.map((tz) => (
                <option key={tz} value={tz} className="bg-[#0B1228] text-slate-100">
                  {tz}
                </option>
              ))}
            </select>
          </div>

          <div className="flex justify-end border-t border-white/[0.08] pt-4">
            <Button
              type="submit"
              variant="secondary"
              loading={savingTimezone}
              disabled={
                isAuthenticated &&
                (savingTimezone || !selectedTimezone || selectedTimezone === userTimezone)
              }
            >
              {t('settings.saveButton')}
            </Button>
          </div>
        </form>
      </Card>

      <AccountSecurityCard />
    </div>
  )
}
