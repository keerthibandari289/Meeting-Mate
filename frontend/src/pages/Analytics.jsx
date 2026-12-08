import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  AlertCircle,
  BarChart3,
  Calendar,
  CheckCircle2,
  CheckSquare,
  Clock,
  Download,
  FileAudio,
  Flame,
  Gavel,
  ListChecks,
  Loader2,
  Mic,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  TrendingUp,
  XCircle,
} from 'lucide-react'
import emptyMeetingsImg from '../assets/empty-meetings.svg'
import {
  ActionStatusDonutChart,
  CompletedVsPendingBarChart,
  DurationTrendChart,
  MeetingTrendsChart,
} from '../components/analytics/AnalyticsCharts'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { IllustrationImage } from '../components/common/IllustrationImage'
import { StatusBadge } from '../components/common/StatusBadge'
import { useLanguage } from '../context/LanguageContext'
import { useAuth } from '../hooks/useAuth'
import { formatLocalizedNumber, getLocalizedWeekdayLabels } from '../i18n/formatters'
import { analyticsService } from '../services/analyticsService'
import { downloadAnalyticsReportPdf } from '../utils/analyticsPdfGenerator'
import { parseApiError } from '../utils/errorUtils'
import { formatDurationSeconds, formatMeetingDate } from '../utils/meetingUtils'

const PRESET_RANGES = ['7d', '30d', '3m', '6m', 'all']

const EMPTY_ANALYTICS = {
  meetings: {
    total: 0,
    completed: 0,
    processing: 0,
    failed: 0,
    total_duration_seconds: 0,
    average_duration_seconds: 0,
    longest_duration_seconds: 0,
    shortest_duration_seconds: 0,
    longest_meeting: null,
    shortest_meeting: null,
  },
  action_items: {
    total: 0,
    completed: 0,
    pending: 0,
    in_progress: 0,
    overdue: 0,
    completion_percentage: 0,
  },
  decisions: { total: 0 },
  follow_ups: { total: 0 },
  meeting_trends: [],
  daily_trends: [],
  weekly_trends: [],
  monthly_trends: [],
  duration_trends: [],
  action_status_distribution: [],
  insights: {
    busiest_day: null,
    busiest_weekday: null,
    most_active_period: null,
    average_duration_seconds: 0,
    total_decisions: 0,
    total_follow_ups: 0,
    action_completion_percentage: 0,
    top_action_item_meetings: [],
  },
}

function formatIsoDate(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function getPresetDates(preset) {
  if (preset === 'all') {
    return { startDate: '', endDate: '' }
  }
  const end = new Date()
  const start = new Date(end)
  if (preset === '7d') start.setDate(end.getDate() - 6)
  else if (preset === '30d') start.setDate(end.getDate() - 29)
  else if (preset === '3m') start.setMonth(end.getMonth() - 3)
  else if (preset === '6m') start.setMonth(end.getMonth() - 6)
  return {
    startDate: formatIsoDate(start),
    endDate: formatIsoDate(end),
  }
}

export default function Analytics() {
  const { isAuthenticated } = useAuth()
  const { uiLanguage, t } = useLanguage()

  const [preset, setPreset] = useState('all')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [granularity, setGranularity] = useState('daily')

  const [analytics, setAnalytics] = useState(() => (isAuthenticated ? null : EMPTY_ANALYTICS))
  const [loading, setLoading] = useState(() => isAuthenticated)
  const [error, setError] = useState('')
  const [exportingPdf, setExportingPdf] = useState(false)
  const [pdfNotice, setPdfNotice] = useState('')
  const [pdfError, setPdfError] = useState('')

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim())
    }, 260)
    return () => clearTimeout(timer)
  }, [searchInput])

  const dateRangeInvalid = Boolean(startDate && endDate && startDate > endDate)

  const loadAnalytics = useCallback(async () => {
    if (dateRangeInvalid) {
      setError(t('analytics.filters.invalidRange'))
      setLoading(false)
      return
    }

    if (!isAuthenticated) {
      setError('')
      setAnalytics(EMPTY_ANALYTICS)
      setLoading(false)
      return
    }

    setLoading(true)
    setError('')
    try {
      const data = await analyticsService.getOverview({
        startDate,
        endDate,
        status: statusFilter,
        search: debouncedSearch,
        granularity,
      })
      setAnalytics(data)
    } catch (err) {
      setError(parseApiError(err, 'errors.fallback').message)
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated, startDate, endDate, statusFilter, debouncedSearch, granularity, dateRangeInvalid, t])

  useEffect(() => {
    loadAnalytics()
  }, [loadAnalytics])

  const handleSelectPreset = (nextPreset) => {
    setPreset(nextPreset)
    const range = getPresetDates(nextPreset)
    setStartDate(range.startDate)
    setEndDate(range.endDate)
  }

  const handleResetFilters = () => {
    setPreset('all')
    setStartDate('')
    setEndDate('')
    setStatusFilter('')
    setSearchInput('')
    setDebouncedSearch('')
    setGranularity('daily')
    setPdfNotice('')
  }

  const handleDownloadReport = async () => {
    if (!isAuthenticated) {
      setPdfNotice('')
      setPdfError(t('analytics.reportLoginRequired'))
      return
    }
    if (!analytics || exportingPdf) return
    setExportingPdf(true)
    setPdfNotice('')
    setPdfError('')
    try {
      downloadAnalyticsReportPdf({
        analytics,
        filters: { startDate, endDate, status: statusFilter, search: debouncedSearch },
        granularity,
        uiLanguage,
        t,
      })
      setPdfNotice(t('analytics.reportReady'))
    } catch {
      setPdfError(t('analytics.reportFailed'))
    } finally {
      setExportingPdf(false)
    }
  }

  const meetingsStats = analytics?.meetings || {}
  const actionsStats = analytics?.action_items || {}
  const insights = analytics?.insights || {}

  const mondayFirstWeekdays = useMemo(() => {
    const sunFirst = getLocalizedWeekdayLabels(uiLanguage, 'long')
    return sunFirst.length === 7 ? [...sunFirst.slice(1), sunFirst[0]] : []
  }, [uiLanguage])

  const trendData = useMemo(() => {
    if (!analytics) return []
    if (granularity === 'weekly') return analytics.weekly_trends || []
    if (granularity === 'monthly') return analytics.monthly_trends || []
    return analytics.daily_trends || []
  }, [analytics, granularity])

  const hasFilters = Boolean(startDate || endDate || statusFilter || debouncedSearch)
  const isEmptyState = !loading && !error && (meetingsStats.total || 0) === 0

  const overviewCards = [
    {
      key: 'totalMeetings',
      label: t('analytics.cards.totalMeetings'),
      value: formatLocalizedNumber(meetingsStats.total || 0, uiLanguage),
      icon: FileAudio,
      tone: 'border-indigo-400/30 bg-indigo-500/15 text-indigo-300',
    },
    {
      key: 'completedMeetings',
      label: t('analytics.cards.completedMeetings'),
      value: formatLocalizedNumber(meetingsStats.completed || 0, uiLanguage),
      icon: CheckCircle2,
      tone: 'border-emerald-400/30 bg-emerald-500/15 text-emerald-300',
    },
    {
      key: 'processingMeetings',
      label: t('analytics.cards.processingMeetings'),
      value: formatLocalizedNumber(meetingsStats.processing || 0, uiLanguage),
      icon: Loader2,
      tone: 'border-cyan-400/30 bg-cyan-500/15 text-cyan-300',
    },
    {
      key: 'failedMeetings',
      label: t('analytics.cards.failedMeetings'),
      value: formatLocalizedNumber(meetingsStats.failed || 0, uiLanguage),
      icon: XCircle,
      tone: 'border-rose-400/30 bg-rose-500/15 text-rose-300',
    },
    {
      key: 'totalDuration',
      label: t('analytics.cards.totalDuration'),
      value: formatDurationSeconds(meetingsStats.total_duration_seconds || 0, t, uiLanguage),
      icon: Clock,
      tone: 'border-violet-400/30 bg-violet-500/15 text-violet-300',
    },
    {
      key: 'totalActionItems',
      label: t('analytics.cards.totalActionItems'),
      value: formatLocalizedNumber(actionsStats.total || 0, uiLanguage),
      icon: ListChecks,
      tone: 'border-blue-400/30 bg-blue-500/15 text-blue-300',
    },
    {
      key: 'completedActionItems',
      label: t('analytics.cards.completedActionItems'),
      value: formatLocalizedNumber(actionsStats.completed || 0, uiLanguage),
      icon: CheckSquare,
      tone: 'border-emerald-400/30 bg-emerald-500/15 text-emerald-300',
    },
    {
      key: 'pendingActionItems',
      label: t('analytics.cards.pendingActionItems'),
      value: formatLocalizedNumber(actionsStats.pending || 0, uiLanguage),
      icon: Activity,
      tone: 'border-amber-400/30 bg-amber-500/15 text-amber-300',
    },
  ]

  const busiestWeekdayName =
    insights.busiest_weekday && mondayFirstWeekdays[insights.busiest_weekday.weekday]
      ? mondayFirstWeekdays[insights.busiest_weekday.weekday]
      : null

  return (
    <div className="space-y-6">
      {/* Page Hero Header */}
      <Card variant="gradient" className="overflow-hidden">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-xs font-semibold text-cyan-200">
              <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('analytics.badge')}</span>
            </div>
            <h1 className="font-display text-2xl font-bold tracking-tight text-white sm:text-3xl">
              {t('analytics.title')}
            </h1>
            <p className="max-w-2xl text-sm text-slate-300">{t('analytics.subtitle')}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              type="button"
              variant="secondary"
              onClick={loadAnalytics}
              disabled={loading}
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('common.refresh')}</span>
            </Button>

            <Button
              type="button"
              onClick={handleDownloadReport}
              loading={exportingPdf}
              disabled={loading || !analytics}
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              <span>
                {exportingPdf ? t('analytics.downloadingReport') : t('analytics.downloadReport')}
              </span>
            </Button>
          </div>
        </div>

        {pdfNotice && (
          <p className="mt-3 text-xs font-medium text-cyan-200">{pdfNotice}</p>
        )}
        {pdfError && (
          <p role="alert" className="mt-3 text-xs font-medium text-rose-200">
            {pdfError}
          </p>
        )}
      </Card>

      {/* Filters Bar */}
      <Card>
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-sm font-semibold text-white">
              {t('analytics.filters.title')}
            </h2>

            {hasFilters && (
              <Button type="button" variant="ghost" size="sm" onClick={handleResetFilters}>
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t('analytics.filters.reset')}</span>
              </Button>
            )}
          </div>

          {/* Preset Time Range Chips */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-slate-400">
              {t('analytics.filters.rangeLabel')}:
            </span>
            {PRESET_RANGES.map((key) => {
              const active = preset === key
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => handleSelectPreset(key)}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition-all ${
                    active
                      ? 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200 shadow-sm shadow-cyan-500/15'
                      : 'border-white/10 bg-white/[0.04] text-slate-300 hover:border-white/20 hover:text-white'
                  }`}
                >
                  {t(`analytics.filters.presets.${key}`)}
                </button>
              )
            })}
          </div>

          {/* Date Inputs, Status Filter, Search */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label
                htmlFor="analytics-start-date"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
              >
                {t('analytics.filters.startDate')}
              </label>
              <input
                id="analytics-start-date"
                type="date"
                value={startDate}
                onChange={(e) => {
                  setPreset('custom')
                  setStartDate(e.target.value)
                }}
                className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3 py-2 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
              />
            </div>

            <div>
              <label
                htmlFor="analytics-end-date"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
              >
                {t('analytics.filters.endDate')}
              </label>
              <input
                id="analytics-end-date"
                type="date"
                value={endDate}
                onChange={(e) => {
                  setPreset('custom')
                  setEndDate(e.target.value)
                }}
                className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3 py-2 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
              />
            </div>

            <div>
              <label
                htmlFor="analytics-status-filter"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
              >
                {t('analytics.filters.status')}
              </label>
              <select
                id="analytics-status-filter"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3 py-2 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
              >
                <option value="" className="bg-[#0B1228] text-slate-100">
                  {t('analytics.filters.statusAll')}
                </option>
                <option value="completed" className="bg-[#0B1228] text-slate-100">
                  {t('meetingDetails.status.completed')}
                </option>
                <option value="processing" className="bg-[#0B1228] text-slate-100">
                  {t('meetingDetails.status.processing')}
                </option>
                <option value="failed" className="bg-[#0B1228] text-slate-100">
                  {t('meetingDetails.status.failed')}
                </option>
              </select>
            </div>

            <div>
              <label
                htmlFor="analytics-search-filter"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
              >
                {t('analytics.filters.search')}
              </label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  id="analytics-search-filter"
                  type="search"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder={t('analytics.filters.searchPlaceholder')}
                  className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 py-2 ps-9 pe-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                />
              </div>
            </div>
          </div>
        </div>
      </Card>

      {/* Error State */}
      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-400/35 bg-rose-500/15 px-4 py-3 text-sm text-rose-200"
        >
          <div className="flex items-center gap-2.5">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>
              <strong>{t('analytics.loadErrorTitle')}:</strong> {error}
            </span>
          </div>
          <Button type="button" variant="secondary" size="sm" onClick={loadAnalytics}>
            {t('common.retry')}
          </Button>
        </div>
      )}

      {/* Loading Skeletons */}
      {loading && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[1, 2, 3, 4, 5, 6, 7, 8].map((idx) => (
              <div
                key={idx}
                className="mm-shimmer h-28 rounded-2xl border border-white/[0.08]"
              />
            ))}
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="mm-shimmer h-80 rounded-2xl border border-white/[0.08]" />
            <div className="mm-shimmer h-80 rounded-2xl border border-white/[0.08]" />
          </div>
        </div>
      )}

      {/* Empty State */}
      {isEmptyState && (
        <Card className="py-12 text-center">
          <IllustrationImage
            src={emptyMeetingsImg}
            alt={t('analytics.empty.title')}
            className="mx-auto h-32 w-auto"
            fallbackClassName="mx-auto h-16 w-16"
          />
          <h2 className="mt-4 font-display text-lg font-semibold text-white">
            {t('analytics.empty.title')}
          </h2>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-400">
            {t('analytics.empty.body')}
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            {hasFilters && (
              <Button type="button" variant="secondary" onClick={handleResetFilters}>
                {t('analytics.filters.reset')}
              </Button>
            )}
            <Link
              to="/upload"
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-cyan-500 px-4 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-500/25 hover:from-indigo-400 hover:to-cyan-400"
            >
              <Mic className="h-4 w-4" aria-hidden="true" />
              <span>{t('analytics.empty.uploadCta')}</span>
            </Link>
          </div>
        </Card>
      )}

      {/* Populated / Zero-State Analytics Dashboard */}
      {!loading && analytics && (
        <>
          {/* 8 Overview Metric Cards */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {overviewCards.map(({ key, label, value, icon: Icon, tone }) => (
              <Card
                key={key}
                variant="interactive"
                padding="p-5"
                className="flex items-start justify-between gap-3"
              >
                <div className="min-w-0 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    {label}
                  </p>
                  <p className="truncate font-display text-2xl font-bold tabular-nums text-white">
                    {value}
                  </p>
                </div>
                <div
                  className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${tone}`}
                >
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </div>
              </Card>
            ))}
          </div>

          {/* Meeting Duration Analytics */}
          <Card>
            <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-display text-base font-semibold text-white">
                  {t('analytics.duration.title')}
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">{t('analytics.duration.subtitle')}</p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {PRESET_RANGES.map((key) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => handleSelectPreset(key)}
                    className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                      preset === key
                        ? 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200'
                        : 'border-white/10 bg-white/[0.04] text-slate-400 hover:text-white'
                    }`}
                  >
                    {t(`analytics.filters.presets.${key}`)}
                  </button>
                ))}
              </div>
            </div>

            <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  {t('analytics.duration.totalLabel')}
                </p>
                <p className="mt-1 font-display text-lg font-bold tabular-nums text-cyan-300">
                  {formatDurationSeconds(meetingsStats.total_duration_seconds || 0, t, uiLanguage)}
                </p>
              </div>
              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  {t('analytics.duration.averageLabel')}
                </p>
                <p className="mt-1 font-display text-lg font-bold tabular-nums text-indigo-300">
                  {formatDurationSeconds(meetingsStats.average_duration_seconds || 0, t, uiLanguage)}
                </p>
              </div>
              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  {t('analytics.duration.longestLabel')}
                </p>
                <p className="mt-1 font-display text-lg font-bold tabular-nums text-white">
                  {formatDurationSeconds(meetingsStats.longest_duration_seconds || 0, t, uiLanguage)}
                </p>
                {meetingsStats.longest_meeting && (
                  <p className="mt-0.5 truncate text-[11px] text-slate-400">
                    {meetingsStats.longest_meeting.title}
                  </p>
                )}
              </div>
              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  {t('analytics.duration.shortestLabel')}
                </p>
                <p className="mt-1 font-display text-lg font-bold tabular-nums text-white">
                  {formatDurationSeconds(meetingsStats.shortest_duration_seconds || 0, t, uiLanguage)}
                </p>
                {meetingsStats.shortest_meeting && (
                  <p className="mt-0.5 truncate text-[11px] text-slate-400">
                    {meetingsStats.shortest_meeting.title}
                  </p>
                )}
              </div>
            </div>

            <DurationTrendChart
              data={analytics.duration_trends || []}
              uiLanguage={uiLanguage}
              t={t}
            />
          </Card>

          {/* Action Item Analytics & Meeting Trends */}
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Action Item Analytics */}
            <Card className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="font-display text-base font-semibold text-white">
                    {t('analytics.actions.title')}
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-400">
                    {t('analytics.actions.subtitle')}
                  </p>
                </div>
                {Number(actionsStats.overdue) > 0 && (
                  <StatusBadge tone="red" dot>
                    {t('analytics.actions.overdue')}:{' '}
                    {formatLocalizedNumber(actionsStats.overdue, uiLanguage)}
                  </StatusBadge>
                )}
              </div>

              {/* Progress Indicator */}
              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4">
                <div className="mb-2 flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-200">
                    {t('analytics.actions.completionRate')}
                  </span>
                  <span className="font-mono font-bold tabular-nums text-cyan-300">
                    {formatLocalizedNumber(actionsStats.completion_percentage || 0, uiLanguage)}%
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-white/[0.07]">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-400 transition-all duration-500"
                    style={{ width: `${Math.min(100, Math.max(0, Number(actionsStats.completion_percentage) || 0))}%` }}
                  />
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  {t('analytics.actions.donutTitle')}
                </h3>
                <ActionStatusDonutChart
                  actionItems={actionsStats}
                  uiLanguage={uiLanguage}
                  t={t}
                />
              </div>

              <div className="space-y-2 border-t border-white/[0.08] pt-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  {t('analytics.actions.barTitle')}
                </h3>
                <CompletedVsPendingBarChart
                  actionItems={actionsStats}
                  uiLanguage={uiLanguage}
                  t={t}
                />
              </div>
            </Card>

            {/* Meeting Trends */}
            <Card className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-display text-base font-semibold text-white">
                    {t('analytics.trends.title')}
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-400">
                    {t('analytics.trends.subtitle')}
                  </p>
                </div>

                <div className="inline-flex rounded-xl border border-white/12 bg-[#080E23]/85 p-1">
                  {['daily', 'weekly', 'monthly'].map((mode) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => setGranularity(mode)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-all ${
                        granularity === mode
                          ? 'bg-indigo-500/30 text-cyan-200 shadow-sm'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      {t(`analytics.trends.${mode}`)}
                    </button>
                  ))}
                </div>
              </div>

              <MeetingTrendsChart data={trendData} uiLanguage={uiLanguage} t={t} />
            </Card>
          </div>

          {/* Meeting Insights Section */}
          <Card>
            <div className="mb-5 flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-violet-400/30 bg-violet-500/15 text-violet-300">
                <Sparkles className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <h2 className="font-display text-base font-semibold text-white">
                  {t('analytics.insights.title')}
                </h2>
                <p className="text-xs text-slate-400">{t('analytics.insights.subtitle')}</p>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  <Flame className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
                  <span>{t('analytics.insights.busiestDay')}</span>
                </div>
                <p className="mt-2 font-display text-lg font-bold text-white">
                  {insights.busiest_day ? insights.busiest_day.date : t('common.notAvailable')}
                </p>
                {insights.busiest_day && (
                  <p className="mt-0.5 text-xs text-cyan-300">
                    {t('analytics.insights.meetingsCount', {
                      count: formatLocalizedNumber(insights.busiest_day.count, uiLanguage),
                    })}
                  </p>
                )}
              </div>

              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  <Calendar className="h-3.5 w-3.5 text-cyan-300" aria-hidden="true" />
                  <span>{t('analytics.insights.busiestWeekday')}</span>
                </div>
                <p className="mt-2 font-display text-lg font-bold text-white">
                  {busiestWeekdayName || t('common.notAvailable')}
                </p>
                {insights.busiest_weekday && (
                  <p className="mt-0.5 text-xs text-cyan-300">
                    {t('analytics.insights.meetingsCount', {
                      count: formatLocalizedNumber(insights.busiest_weekday.count, uiLanguage),
                    })}
                  </p>
                )}
              </div>

              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  <TrendingUp className="h-3.5 w-3.5 text-indigo-300" aria-hidden="true" />
                  <span>{t('analytics.insights.mostActivePeriod')}</span>
                </div>
                <p className="mt-2 font-display text-lg font-bold text-white">
                  {insights.most_active_period
                    ? insights.most_active_period.period
                    : t('common.notAvailable')}
                </p>
                {insights.most_active_period && (
                  <p className="mt-0.5 text-xs text-cyan-300">
                    {t('analytics.insights.meetingsCount', {
                      count: formatLocalizedNumber(insights.most_active_period.count, uiLanguage),
                    })}
                  </p>
                )}
              </div>

              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  <Clock className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                  <span>{t('analytics.insights.avgDuration')}</span>
                </div>
                <p className="mt-2 font-display text-lg font-bold text-white">
                  {formatDurationSeconds(insights.average_duration_seconds || 0, t, uiLanguage)}
                </p>
              </div>

              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  <Gavel className="h-3.5 w-3.5 text-emerald-300" aria-hidden="true" />
                  <span>{t('analytics.insights.totalDecisions')}</span>
                </div>
                <p className="mt-2 font-display text-lg font-bold tabular-nums text-white">
                  {formatLocalizedNumber(insights.total_decisions || 0, uiLanguage)}
                </p>
              </div>

              <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  <ListChecks className="h-3.5 w-3.5 text-cyan-300" aria-hidden="true" />
                  <span>{t('analytics.insights.totalFollowUps')}</span>
                </div>
                <p className="mt-2 font-display text-lg font-bold tabular-nums text-white">
                  {formatLocalizedNumber(insights.total_follow_ups || 0, uiLanguage)}
                </p>
              </div>
            </div>

            {/* Meetings with highest action items */}
            <div className="mt-5 rounded-xl border border-white/[0.08] bg-[#080E23]/75 p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-300">
                  {t('analytics.insights.topActionMeetings')}
                </h3>
                <span className="text-xs font-semibold text-cyan-300">
                  {t('analytics.insights.completionRate')}:{' '}
                  {formatLocalizedNumber(insights.action_completion_percentage || 0, uiLanguage)}%
                </span>
              </div>

              {Array.isArray(insights.top_action_item_meetings) &&
              insights.top_action_item_meetings.length > 0 ? (
                <div className="space-y-2">
                  {insights.top_action_item_meetings.map((item) => (
                    <Link
                      key={item.meeting_id}
                      to={isAuthenticated ? `/meetings/${item.meeting_id}` : '/login'}
                      state={isAuthenticated ? undefined : { from: location }}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.03] px-3.5 py-2.5 text-xs transition-colors hover:border-cyan-400/35 hover:bg-white/[0.06]"
                    >
                      <div className="min-w-0">
                        <p dir="auto" className="truncate font-semibold text-white">
                          {item.title}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          {formatMeetingDate(item.meeting_date, uiLanguage, t)}
                        </p>
                      </div>
                      <StatusBadge tone="blue">
                        {t('analytics.insights.tasksCount', {
                          completed: formatLocalizedNumber(item.completed_count, uiLanguage),
                          total: formatLocalizedNumber(item.action_item_count, uiLanguage),
                        })}
                      </StatusBadge>
                    </Link>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-400">{t('analytics.insights.noTopMeetings')}</p>
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  )
}
