import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Clock3,
  FileAudio,
  ListChecks,
  Mic,
  RefreshCw,
  Sparkles,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import emptyMeetingsImg from '../assets/empty-meetings.svg'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { IllustrationImage } from '../components/common/IllustrationImage'
import { StatusBadge } from '../components/common/StatusBadge'
import { RecentActivityList } from '../components/dashboard/RecentActivityList'
import { StatCard } from '../components/dashboard/StatCard'
import { useAuth } from '../hooks/useAuth'
import { useTranslation } from '../hooks/useTranslation'
import { formatLocalizedNumber } from '../i18n/formatters'
import { meetingService } from '../services/meetingService'
import { parseApiError } from '../utils/errorUtils'
import { formatMeetingDate, getMeetingStatusMeta } from '../utils/meetingUtils'

export default function Dashboard() {
  const { user, isAuthenticated } = useAuth()
  const { t, uiLanguage } = useTranslation()
  const [meetings, setMeetings] = useState([])
  const [actionItems, setActionItems] = useState([])
  const [loading, setLoading] = useState(() => isAuthenticated)
  const [error, setError] = useState('')

  const loadDashboard = useCallback(async () => {
    setError('')
    if (!isAuthenticated) {
      setMeetings([])
      setActionItems([])
      setLoading(false)
      return
    }

    setLoading(true)
    try {
      const [meetingsRes, actionsRes] = await Promise.all([
        meetingService.listMeetings({ sort_by: 'newest_first' }),
        meetingService.listActionItems(),
      ])
      setMeetings(meetingsRes?.meetings || [])
      setActionItems(actionsRes?.action_items || [])
    } catch (err) {
      setError(parseApiError(err, 'dashboard.loadError').message)
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated])

  useEffect(() => {
    loadDashboard()
  }, [loadDashboard])

  const stats = useMemo(() => {
    let completed = 0
    let processing = 0
    let failed = 0
    for (const meeting of meetings) {
      if (meeting.status === 'completed') completed += 1
      else if (meeting.status === 'processing') processing += 1
      else if (meeting.status === 'failed') failed += 1
    }
    return {
      total: meetings.length,
      completed,
      processing,
      failed,
    }
  }, [meetings])

  const actionStats = useMemo(() => {
    let completed = 0
    let inProgress = 0
    let pending = 0
    for (const item of actionItems) {
      if (item.status === 'completed') completed += 1
      else if (item.status === 'in progress') inProgress += 1
      else pending += 1
    }
    const total = actionItems.length
    const completionPct = total > 0 ? Math.round((completed / total) * 100) : 0
    return { total, completed, inProgress, pending, completionPct }
  }, [actionItems])

  const recentMeetings = useMemo(() => meetings.slice(0, 5), [meetings])

  const completedPct = stats.total > 0 ? (stats.completed / stats.total) * 100 : 0
  const processingPct = stats.total > 0 ? (stats.processing / stats.total) * 100 : 0
  const failedPct = stats.total > 0 ? (stats.failed / stats.total) * 100 : 0

  return (
    <div className="space-y-6">
      {/* Hero Welcome Banner */}
      <div className="mm-fade-up mm-gradient-border relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#111942] via-[#171B4E] to-[#0B203B] p-6 shadow-2xl shadow-indigo-950/55 sm:p-7">
        <div
          className="mm-gradient-animate pointer-events-none absolute -end-20 -top-24 h-72 w-72 rounded-full bg-gradient-to-br from-cyan-400/25 via-indigo-500/25 to-rose-500/20 blur-3xl"
          aria-hidden="true"
        />

        <div className="relative z-10 flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
          <div className="space-y-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/[0.08] px-3 py-1 text-xs font-semibold text-cyan-200 backdrop-blur-md">
              <Sparkles className="h-3.5 w-3.5 text-rose-300" aria-hidden="true" />
              <span>{t('common.workspaceSubtitle')}</span>
            </span>
            <h2 className="font-display text-2xl font-extrabold tracking-tight text-white sm:text-3xl">
              {isAuthenticated
                ? t('dashboard.welcomeBack', { name: user?.name || user?.email })
                : t('dashboard.welcomeGuest')}
            </h2>
            <p className="max-w-2xl text-sm text-slate-300">
              {t('dashboard.subtitle')}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Link
              to="/upload"
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 px-4 text-sm font-semibold text-white shadow-lg shadow-indigo-500/30 ring-1 ring-white/20 transition-all hover:from-indigo-400 hover:via-blue-400 hover:to-cyan-400 active:scale-[0.98]"
            >
              <Mic className="h-4 w-4" aria-hidden="true" />
              <span>{t('dashboard.uploadNew')}</span>
            </Link>
            <Link
              to="/meetings"
              className="inline-flex h-10 items-center gap-2 rounded-xl border border-white/15 bg-white/[0.08] px-4 text-sm font-semibold text-white backdrop-blur-md transition-all hover:bg-white/[0.14]"
            >
              <ListChecks className="h-4 w-4 text-cyan-300" aria-hidden="true" />
              <span>{t('dashboard.viewAllMeetings')}</span>
            </Link>
            <Link
              to="/calendar"
              className="inline-flex h-10 items-center gap-2 rounded-xl border border-white/15 bg-white/[0.08] px-4 text-sm font-semibold text-white backdrop-blur-md transition-all hover:bg-white/[0.14]"
            >
              <CalendarDays className="h-4 w-4 text-indigo-300" aria-hidden="true" />
              <span>{t('dashboard.openCalendar')}</span>
            </Link>
          </div>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-400/35 bg-rose-500/12 px-4 py-3 text-sm text-rose-200"
        >
          <div className="flex items-center gap-2.5">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{error}</span>
          </div>
          <Button variant="secondary" size="sm" onClick={loadDashboard}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t('common.retry')}</span>
          </Button>
        </div>
      )}

      {/* Animated Stats Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label={t('dashboard.totalMeetings')}
          value={stats.total}
          helper={t('dashboard.totalHelper')}
          icon={FileAudio}
          tone="blue"
          loading={loading}
          className="mm-fade-up mm-stagger-1"
        />
        <StatCard
          label={t('dashboard.completed')}
          value={stats.completed}
          helper={t('dashboard.completedHelper')}
          icon={CheckCircle2}
          tone="green"
          loading={loading}
          className="mm-fade-up mm-stagger-2"
        />
        <StatCard
          label={t('dashboard.processing')}
          value={stats.processing}
          helper={t('dashboard.processingHelper')}
          icon={Clock3}
          tone="amber"
          loading={loading}
          className="mm-fade-up mm-stagger-3"
        />
        <StatCard
          label={t('dashboard.failed')}
          value={stats.failed}
          helper={t('dashboard.failedHelper')}
          icon={AlertTriangle}
          tone="red"
          loading={loading}
          className="mm-fade-up mm-stagger-4"
        />
      </div>

      {/* Real-Data Visual Distribution Bar (only rendered when actual meeting/action data exists) */}
      {!loading && (stats.total > 0 || actionStats.total > 0) && (
        <div className="grid gap-4 lg:grid-cols-12">
          {stats.total > 0 && (
            <Card className={actionStats.total > 0 ? 'lg:col-span-7' : 'lg:col-span-12'} padding="p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  {t('dashboard.totalMeetings')}
                </span>
                <span className="font-mono text-xs font-semibold tabular-nums text-cyan-300">
                  {formatLocalizedNumber(Math.round(completedPct), uiLanguage)}% {t('dashboard.completed')}
                </span>
              </div>

              <div className="flex h-3 w-full overflow-hidden rounded-full bg-white/[0.06] p-0.5">
                {completedPct > 0 && (
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400 transition-all duration-500"
                    style={{ width: `${completedPct}%` }}
                  />
                )}
                {processingPct > 0 && (
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-amber-400 to-orange-400 transition-all duration-500"
                    style={{ width: `${processingPct}%` }}
                  />
                )}
                {failedPct > 0 && (
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-rose-500 to-pink-500 transition-all duration-500"
                    style={{ width: `${failedPct}%` }}
                  />
                )}
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-300">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-emerald-400" />
                  {t('dashboard.completed')}: <strong className="tabular-nums text-white">{formatLocalizedNumber(stats.completed, uiLanguage)}</strong>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-amber-400" />
                  {t('dashboard.processing')}: <strong className="tabular-nums text-white">{formatLocalizedNumber(stats.processing, uiLanguage)}</strong>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-rose-400" />
                  {t('dashboard.failed')}: <strong className="tabular-nums text-white">{formatLocalizedNumber(stats.failed, uiLanguage)}</strong>
                </span>
              </div>
            </Card>
          )}

          {actionStats.total > 0 && (
            <Card className={stats.total > 0 ? 'lg:col-span-5' : 'lg:col-span-12'} padding="p-5">
              <div className="flex items-center justify-between gap-4">
                <div className="space-y-1.5">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    {t('meetingDetails.actionItemsTitle')}
                  </span>
                  <p className="font-display text-2xl font-bold tabular-nums text-white">
                    {formatLocalizedNumber(actionStats.completed, uiLanguage)} / {formatLocalizedNumber(actionStats.total, uiLanguage)}
                  </p>
                  <div className="flex flex-wrap gap-3 text-xs text-slate-400">
                    <span>
                      {t('meetingDetails.actionStatus.inProgress')}:{' '}
                      <strong className="tabular-nums text-amber-300">
                        {formatLocalizedNumber(actionStats.inProgress, uiLanguage)}
                      </strong>
                    </span>
                    <span>
                      {t('meetingDetails.actionStatus.pending')}:{' '}
                      <strong className="tabular-nums text-slate-200">
                        {formatLocalizedNumber(actionStats.pending, uiLanguage)}
                      </strong>
                    </span>
                  </div>
                </div>

                <div className="relative flex h-16 w-16 shrink-0 items-center justify-center">
                  <svg className="h-16 w-16 -rotate-90" viewBox="0 0 64 64" aria-hidden="true">
                    <circle
                      cx="32"
                      cy="32"
                      r="26"
                      fill="none"
                      stroke="rgba(255,255,255,0.08)"
                      strokeWidth="6"
                    />
                    <circle
                      cx="32"
                      cy="32"
                      r="26"
                      fill="none"
                      stroke="url(#dashActionGrad)"
                      strokeWidth="6"
                      strokeLinecap="round"
                      strokeDasharray={2 * Math.PI * 26}
                      strokeDashoffset={
                        2 * Math.PI * 26 * (1 - actionStats.completionPct / 100)
                      }
                    />
                    <defs>
                      <linearGradient id="dashActionGrad" x1="0" y1="0" x2="1" y2="1">
                        <stop offset="0%" stopColor="#6366F1" />
                        <stop offset="100%" stopColor="#22D3EE" />
                      </linearGradient>
                    </defs>
                  </svg>
                  <span className="font-mono text-xs font-bold tabular-nums text-white">
                    {formatLocalizedNumber(actionStats.completionPct, uiLanguage)}%
                  </span>
                </div>
              </div>
            </Card>
          )}
        </div>
      )}

      {/* Recent Meetings & Activity */}
      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h3 className="font-display text-base font-semibold text-white">
                {t('dashboard.recentMeetingsTitle')}
              </h3>
              <p className="text-xs text-slate-400">
                {t('dashboard.recentMeetingsSubtitle')}
              </p>
            </div>
            <Link
              to="/meetings"
              className="inline-flex items-center gap-1 text-xs font-semibold text-cyan-300 transition-colors hover:text-cyan-200"
            >
              <span>{t('dashboard.viewAll')}</span>
              <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
            </Link>
          </div>

          {loading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((idx) => (
                <div
                  key={idx}
                  className="mm-shimmer h-16 rounded-xl border border-white/[0.06]"
                />
              ))}
            </div>
          ) : recentMeetings.length === 0 ? (
            <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-10 text-center">
              <IllustrationImage
                src={emptyMeetingsImg}
                alt={t('dashboard.noMeetingsTitle')}
                className="mx-auto h-28 w-auto"
                fallbackClassName="mx-auto h-16 w-16"
              />
              <p className="mt-3 text-sm font-semibold text-white">
                {t('dashboard.noMeetingsTitle')}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {t('dashboard.noMeetingsBody')}
              </p>
              <Link
                to="/upload"
                className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-500 to-cyan-500 px-4 py-2 text-xs font-semibold text-white shadow-md shadow-indigo-500/25 hover:from-indigo-400 hover:to-cyan-400"
              >
                <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t('dashboard.uploadNew')}</span>
              </Link>
            </div>
          ) : (
            <div className="space-y-1.5">
              {recentMeetings.map((meeting) => {
                const statusMeta = getMeetingStatusMeta(meeting.status, t)
                return (
                  <Link
                    key={meeting.id}
                    to={isAuthenticated ? `/meetings/${meeting.id}` : '/login'}
                    state={isAuthenticated ? undefined : { from: { pathname: '/meetings' } }}
                    className="group flex items-center justify-between gap-3 rounded-xl border border-transparent px-3 py-3 transition-all hover:border-white/10 hover:bg-white/[0.05]"
                  >
                    <div className="min-w-0">
                      <p dir="auto" className="truncate text-sm font-semibold text-slate-100 transition-colors group-hover:text-cyan-200">
                        {meeting.title}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-400">
                        {formatMeetingDate(meeting.meeting_date, uiLanguage, t)}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2.5">
                      <StatusBadge tone={statusMeta.tone} dot>
                        {statusMeta.label}
                      </StatusBadge>
                      <ArrowRight
                        className="h-4 w-4 text-slate-500 transition-transform group-hover:translate-x-0.5 group-hover:text-cyan-300 rtl:rotate-180"
                        aria-hidden="true"
                      />
                    </div>
                  </Link>
                )
              })}
            </div>
          )}
        </Card>

        <Card className="lg:col-span-2">
          <div className="mb-4">
            <h3 className="font-display text-base font-semibold text-white">
              {t('dashboard.recentActivityTitle')}
            </h3>
            <p className="text-xs text-slate-400">
              {t('dashboard.recentActivitySubtitle')}
            </p>
          </div>
          <RecentActivityList
            meetings={meetings}
            actionItems={actionItems}
            loading={loading}
          />
        </Card>
      </div>
    </div>
  )
}
