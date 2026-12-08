import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Filter,
  Mic,
  RefreshCw,
  Search,
  SortDesc,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import emptyMeetingsImg from '../assets/empty-meetings.svg'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { ConfirmDialog } from '../components/common/ConfirmDialog'
import { IllustrationImage } from '../components/common/IllustrationImage'
import { MeetingCard } from '../components/meetings/MeetingCard'
import { useLanguage } from '../context/LanguageContext'
import { useAuth } from '../hooks/useAuth'
import { formatLocalizedNumber } from '../i18n/formatters'
import { meetingService } from '../services/meetingService'
import { parseApiError } from '../utils/errorUtils'

const PAGE_SIZE = 6

const STATUS_OPTIONS = [
  { value: '', labelKey: 'meetings.statusOptions.all' },
  { value: 'completed', labelKey: 'meetings.statusOptions.completed' },
  { value: 'processing', labelKey: 'meetings.statusOptions.processing' },
  { value: 'failed', labelKey: 'meetings.statusOptions.failed' },
]

const SORT_OPTIONS = [
  { value: 'newest_first', labelKey: 'meetings.sortOptions.newest_first', sortBy: 'newest_first', order: undefined },
  { value: 'oldest_first', labelKey: 'meetings.sortOptions.oldest_first', sortBy: 'oldest_first', order: undefined },
  { value: 'meeting_date_desc', labelKey: 'meetings.sortOptions.meeting_date_desc', sortBy: 'meeting_date', order: 'desc' },
  { value: 'meeting_date_asc', labelKey: 'meetings.sortOptions.meeting_date_asc', sortBy: 'meeting_date', order: 'asc' },
  { value: 'title_asc', labelKey: 'meetings.sortOptions.title_asc', sortBy: 'title_asc', order: undefined },
  { value: 'title_desc', labelKey: 'meetings.sortOptions.title_desc', sortBy: 'title_desc', order: undefined },
]

export default function Meetings() {
  const { isAuthenticated } = useAuth()
  const { languages, uiLanguage, t } = useLanguage()

  const [searchInput, setSearchInput] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sortOption, setSortOption] = useState('newest_first')
  const [page, setPage] = useState(1)

  const [meetings, setMeetings] = useState([])
  const [loading, setLoading] = useState(() => isAuthenticated)
  const [error, setError] = useState('')

  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput.trim())
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  const loadMeetings = useCallback(async () => {
    setError('')
    const sortCfg = SORT_OPTIONS.find((opt) => opt.value === sortOption) || SORT_OPTIONS[0]

    if (!isAuthenticated) {
      setMeetings([])
      setPage(1)
      setLoading(false)
      return
    }

    setLoading(true)
    try {
      const params = {
        sort_by: sortCfg.sortBy,
        ...(sortCfg.order ? { order: sortCfg.order } : {}),
        ...(statusFilter ? { status: statusFilter } : {}),
        ...(debouncedSearch ? { title: debouncedSearch } : {}),
      }
      const res = await meetingService.filterMeetings(params)
      const nextMeetings = res?.meetings || []
      setMeetings(nextMeetings)
      const nextTotalPages = Math.max(1, Math.ceil(nextMeetings.length / PAGE_SIZE))
      setPage((prev) => Math.min(Math.max(1, prev), nextTotalPages))
    } catch (err) {
      setError(parseApiError(err, 'meetings.loadError').message)
    } finally {
      setLoading(false)
    }
  }, [debouncedSearch, isAuthenticated, statusFilter, sortOption])

  useEffect(() => {
    loadMeetings()
  }, [loadMeetings])

  const totalPages = Math.max(1, Math.ceil(meetings.length / PAGE_SIZE))
  const currentPage = Math.min(page, totalPages)
  const visibleMeetings = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return meetings.slice(start, start + PAGE_SIZE)
  }, [meetings, currentPage])

  useEffect(() => {
    setPage((prev) => Math.min(Math.max(1, prev), totalPages))
  }, [totalPages])

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    setDeleteError('')
    try {
      await meetingService.deleteMeeting(deleteTarget.id)
      setDeleteTarget(null)
      await loadMeetings()
    } catch (err) {
      setDeleteError(parseApiError(err, 'meetings.deleteError').message)
    } finally {
      setDeleting(false)
    }
  }

  const handleResetFilters = () => {
    setSearchInput('')
    setDebouncedSearch('')
    setStatusFilter('')
    setSortOption('newest_first')
    setPage(1)
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="font-display text-2xl font-bold tracking-tight text-white">
            {t('meetings.heading')}
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            {t('meetings.subheading')}
          </p>
        </div>

        <Link
          to="/upload"
          className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 px-4 text-sm font-semibold text-white shadow-lg shadow-indigo-500/25 ring-1 ring-white/15 transition-all hover:from-indigo-400 hover:via-blue-400 hover:to-cyan-400 active:scale-[0.98]"
        >
          <Mic className="h-4 w-4" aria-hidden="true" />
          <span>{t('meetings.uploadNew')}</span>
        </Link>
      </div>

      <Card variant="featured" padding="p-4">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="relative md:col-span-5">
            <label htmlFor="meetings-search" className="sr-only">
              {t('meetings.searchLabel')}
            </label>
            <Search
              className="pointer-events-none absolute start-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              id="meetings-search"
              name="search"
              type="search"
              aria-label={t('meetings.searchLabel')}
              placeholder={t('meetings.searchPlaceholder')}
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              className="h-10 w-full rounded-xl border border-white/12 bg-[#090F24]/90 ps-10 pe-3.5 text-sm text-slate-100 placeholder:text-slate-500 transition-colors focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            />
          </div>

          <div className="relative md:col-span-3">
            <label htmlFor="meetings-status-filter" className="sr-only">
              {t('meetings.filterStatusLabel')}
            </label>
            <Filter
              className="pointer-events-none absolute start-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-cyan-400"
              aria-hidden="true"
            />
            <select
              id="meetings-status-filter"
              name="status"
              aria-label={t('meetings.filterStatusLabel')}
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value)
                setPage(1)
              }}
              className="h-10 w-full rounded-xl border border-white/12 bg-[#090F24]/90 ps-10 pe-3 text-sm text-slate-200 transition-colors focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt.value || 'all'} value={opt.value} className="bg-[#0B1228] text-slate-100">
                  {t(opt.labelKey)}
                </option>
              ))}
            </select>
          </div>

          <div className="relative md:col-span-3">
            <label htmlFor="meetings-sort-order" className="sr-only">
              {t('meetings.sortLabel')}
            </label>
            <SortDesc
              className="pointer-events-none absolute start-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-indigo-400"
              aria-hidden="true"
            />
            <select
              id="meetings-sort-order"
              name="sort"
              aria-label={t('meetings.sortLabel')}
              value={sortOption}
              onChange={(e) => {
                setSortOption(e.target.value)
                setPage(1)
              }}
              className="h-10 w-full rounded-xl border border-white/12 bg-[#090F24]/90 ps-10 pe-3 text-sm text-slate-200 transition-colors focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            >
              {SORT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value} className="bg-[#0B1228] text-slate-100">
                  {t(opt.labelKey)}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center md:col-span-1">
            <Button
              variant="secondary"
              className="w-full"
              onClick={loadMeetings}
              aria-label={t('meetings.refreshAria')}
              title={t('meetings.refreshAria')}
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            </Button>
          </div>
        </div>
      </Card>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-400/35 bg-rose-500/12 px-4 py-3 text-sm text-rose-200"
        >
          <div className="flex items-center gap-2.5">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{error}</span>
          </div>
          <Button variant="secondary" size="sm" onClick={loadMeetings}>
            {t('common.retry')}
          </Button>
        </div>
      )}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3, 4, 5, 6].map((idx) => (
            <div
              key={idx}
              className="mm-glass-card h-56 rounded-2xl p-5"
            >
              <div className="mm-shimmer h-5 w-2/3 rounded-lg" />
              <div className="mm-shimmer mt-3 h-3 w-1/2 rounded" />
              <div className="mm-shimmer mt-5 h-24 rounded-xl" />
            </div>
          ))}
        </div>
      ) : meetings.length === 0 ? (
        <Card className="py-12 text-center">
          <IllustrationImage
            src={emptyMeetingsImg}
            alt={t('meetings.emptyTitle')}
            className="mx-auto h-32 w-auto"
            fallbackClassName="mx-auto h-16 w-16"
          />
          <h3 className="mt-4 font-display text-base font-semibold text-white">
            {debouncedSearch || statusFilter
              ? t('meetings.noMatchingTitle')
              : t('meetings.emptyTitle')}
          </h3>
          <p className="mt-1 text-sm text-slate-400">
            {debouncedSearch || statusFilter
              ? t('meetings.noMatchingBody')
              : t('meetings.emptyBody')}
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            {(debouncedSearch || statusFilter) && (
              <Button variant="secondary" onClick={handleResetFilters}>
                {t('meetings.clearFilters')}
              </Button>
            )}
            <Link
              to="/upload"
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-cyan-500 px-4 text-sm font-semibold text-white shadow-lg shadow-indigo-500/25 hover:from-indigo-400 hover:to-cyan-400"
            >
              <Mic className="h-4 w-4" aria-hidden="true" />
              <span>{t('meetings.uploadMeeting')}</span>
            </Link>
          </div>
        </Card>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {visibleMeetings.map((meeting) => (
              <MeetingCard
                key={meeting.id}
                meeting={meeting}
                languages={languages}
                onDeleteRequest={(target) => {
                  setDeleteError('')
                  setDeleteTarget(target)
                }}
              />
            ))}
          </div>

          <div className="mm-glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3 text-xs text-slate-300">
            <span>
              {t('meetings.showingRange', {
                start: formatLocalizedNumber((currentPage - 1) * PAGE_SIZE + 1, uiLanguage),
                end: formatLocalizedNumber(Math.min(currentPage * PAGE_SIZE, meetings.length), uiLanguage),
                total: formatLocalizedNumber(meetings.length, uiLanguage),
              })}
            </span>

            {totalPages > 1 && (
              <div className="flex items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={currentPage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                  <span>{t('common.previous')}</span>
                </Button>
                <span className="px-2 font-mono font-medium text-slate-200 tabular-nums">
                  {t('meetings.pageOf', {
                    current: formatLocalizedNumber(currentPage, uiLanguage),
                    total: formatLocalizedNumber(totalPages, uiLanguage),
                  })}
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={currentPage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  <span>{t('common.next')}</span>
                  <ChevronRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                </Button>
              </div>
            )}
          </div>
        </>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={t('meetings.deleteTitle')}
        description={
          deleteTarget
            ? t('meetings.deleteDescription', { title: deleteTarget.title })
            : ''
        }
        confirmLabel={t('meetings.deleteConfirm')}
        loading={deleting}
        error={deleteError}
        onCancel={() => {
          if (!deleting) {
            setDeleteTarget(null)
            setDeleteError('')
          }
        }}
        onConfirm={handleConfirmDelete}
      />
    </div>
  )
}
