import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  CalendarDays,
  CalendarPlus,
  Clock,
  Edit3,
  ExternalLink,
  Globe,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import emptyCalendarImg from '../assets/empty-calendar.svg'
import {
  CalendarEventModal,
  CalendarGrid,
  MeetingSuggestionsSection,
  UpcomingMeetingsList,
} from '../components/calendar'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { ConfirmDialog } from '../components/common/ConfirmDialog'
import { FormattedContent } from '../components/common/FormattedContent'
import { IllustrationImage } from '../components/common/IllustrationImage'
import { StatusBadge } from '../components/common/StatusBadge'
import { useAuth } from '../hooks/useAuth'
import { useTranslation } from '../hooks/useTranslation'
import { calendarService } from '../services/calendarService'
import { languageService } from '../services/languageService'
import { meetingService } from '../services/meetingService'
import {
  formatSelectedDateHeading,
  formatTimeDisplay,
  getEventStatusBadgeMeta,
  getMonthRange,
  getSupportedTimezones,
  getTodayInTimezone,
  parseIsoDateParts,
  sortEventsChronologically,
} from '../utils/calendarUtils'
import { parseApiError } from '../utils/errorUtils'

const MONTH_STATUS_FILTERS = [
  { value: 'all', labelKey: 'calendar.statusFilters.all' },
  { value: 'confirmed', labelKey: 'calendar.statusFilters.confirmed' },
  { value: 'tentative', labelKey: 'calendar.statusFilters.tentative' },
  { value: 'cancelled', labelKey: 'calendar.statusFilters.cancelled' },
]

export default function Calendar() {
  const { user, isAuthenticated, syncUser } = useAuth()
  const { t, uiLanguage } = useTranslation()
  const userTimezone = user?.timezone || 'UTC'

  const todayDate = useMemo(() => getTodayInTimezone(userTimezone), [userTimezone])
  const initialTodayParts = useMemo(
    () => parseIsoDateParts(todayDate) || { year: 2026, monthIndex: 0, day: 1 },
    [todayDate]
  )

  const [viewYear, setViewYear] = useState(initialTodayParts.year)
  const [viewMonthIndex, setViewMonthIndex] = useState(initialTodayParts.monthIndex)
  const [selectedDate, setSelectedDate] = useState(todayDate)
  const [monthStatusFilter, setMonthStatusFilter] = useState('all')

  const [monthEvents, setMonthEvents] = useState([])
  const [monthLoading, setMonthLoading] = useState(() => isAuthenticated)
  const [monthError, setMonthError] = useState('')

  const [upcomingEvents, setUpcomingEvents] = useState([])
  const [upcomingLoading, setUpcomingLoading] = useState(() => isAuthenticated)
  const [upcomingError, setUpcomingError] = useState('')

  const [suggestions, setSuggestions] = useState([])
  const [suggestionsLoading, setSuggestionsLoading] = useState(() => isAuthenticated)
  const [suggestionsError, setSuggestionsError] = useState('')
  const [suggestionFilter, setSuggestionFilter] = useState('all')
  const [extractingSuggestions, setExtractingSuggestions] = useState(false)

  const [meetings, setMeetings] = useState([])

  const [timezoneSaving, setTimezoneSaving] = useState(false)
  const [timezoneNotice, setTimezoneNotice] = useState('')
  const [timezoneError, setTimezoneError] = useState('')
  const [authWarning, setAuthWarning] = useState('')

  const [modalOpen, setModalOpen] = useState(false)
  const [modalMode, setModalMode] = useState('create')
  const [editingEvent, setEditingEvent] = useState(null)
  const [modalSubmitting, setModalSubmitting] = useState(false)
  const [modalError, setModalError] = useState('')

  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  const [refreshTick, setRefreshTick] = useState(0)

  const timezoneOptions = useMemo(
    () => getSupportedTimezones(userTimezone),
    [userTimezone]
  )

  const monthRange = useMemo(
    () => getMonthRange(viewYear, viewMonthIndex, uiLanguage),
    [viewYear, viewMonthIndex, uiLanguage]
  )

  useEffect(() => {
    if (!isAuthenticated) {
      setMeetings([])
      return undefined
    }
    let active = true
    async function loadMeetings() {
      try {
        const res = await meetingService.listMeetings()
        if (active) {
          setMeetings(res?.meetings || [])
        }
      } catch {
        // Non-blocking
      }
    }
    loadMeetings()
    return () => {
      active = false
    }
  }, [isAuthenticated])

  useEffect(() => {
    if (!isAuthenticated) {
      setMonthEvents([])
      setMonthError('')
      setMonthLoading(false)
      return undefined
    }
    let active = true
    async function loadMonthEvents() {
      setMonthLoading(true)
      setMonthError('')
      try {
        const params = {
          start_date: monthRange.startDate,
          end_date: monthRange.endDate,
          view: 'all',
        }
        if (monthStatusFilter !== 'all') {
          params.status = monthStatusFilter
        }
        const res = await calendarService.listEvents(params)
        if (active) {
          setMonthEvents(res?.events || [])
        }
      } catch (err) {
        if (active) {
          setMonthError(parseApiError(err, 'calendar.monthLoadError').message)
        }
      } finally {
        if (active) {
          setMonthLoading(false)
        }
      }
    }
    loadMonthEvents()
    return () => {
      active = false
    }
  }, [isAuthenticated, monthRange.startDate, monthRange.endDate, monthStatusFilter, refreshTick])

  const loadUpcomingEvents = useCallback(async () => {
    if (!isAuthenticated) {
      setUpcomingEvents([])
      setUpcomingError('')
      setUpcomingLoading(false)
      return
    }
    setUpcomingLoading(true)
    setUpcomingError('')
    try {
      const res = await calendarService.listEvents({ view: 'upcoming' })
      setUpcomingEvents(res?.events || [])
    } catch (err) {
      setUpcomingError(parseApiError(err, 'calendar.upcomingLoadError').message)
    } finally {
      setUpcomingLoading(false)
    }
  }, [isAuthenticated])

  useEffect(() => {
    loadUpcomingEvents()
  }, [loadUpcomingEvents, refreshTick])

  const loadSuggestions = useCallback(async () => {
    if (!isAuthenticated) {
      setSuggestions([])
      setSuggestionsError('')
      setSuggestionsLoading(false)
      return
    }
    setSuggestionsLoading(true)
    setSuggestionsError('')
    try {
      const params =
        suggestionFilter !== 'all' ? { approval_status: suggestionFilter } : {}
      const res = await calendarService.listSuggestions(params)
      setSuggestions(res?.suggestions || [])
    } catch (err) {
      setSuggestionsError(parseApiError(err, 'calendar.suggestionsLoadError').message)
    } finally {
      setSuggestionsLoading(false)
    }
  }, [isAuthenticated, suggestionFilter])

  useEffect(() => {
    loadSuggestions()
  }, [loadSuggestions, refreshTick])

  const triggerCalendarRefresh = useCallback(() => {
    setRefreshTick((prev) => prev + 1)
  }, [])

  const eventsByDate = useMemo(() => {
    const grouped = {}
    for (const evt of sortEventsChronologically(monthEvents)) {
      const key = evt.event_date
      if (!key) continue
      if (!grouped[key]) grouped[key] = []
      grouped[key].push(evt)
    }
    return grouped
  }, [monthEvents])

  const selectedDateEvents = useMemo(
    () => eventsByDate[selectedDate] || [],
    [eventsByDate, selectedDate]
  )

  const navigateToDate = useCallback((isoDate) => {
    const parts = parseIsoDateParts(isoDate)
    if (!parts) return
    setViewYear(parts.year)
    setViewMonthIndex(parts.monthIndex)
    setSelectedDate(isoDate)
  }, [])

  const handlePrevMonth = () => {
    if (viewMonthIndex === 0) {
      setViewYear((y) => y - 1)
      setViewMonthIndex(11)
    } else {
      setViewMonthIndex((m) => m - 1)
    }
  }

  const handleNextMonth = () => {
    if (viewMonthIndex === 11) {
      setViewYear((y) => y + 1)
      setViewMonthIndex(0)
    } else {
      setViewMonthIndex((m) => m + 1)
    }
  }

  const handleGoToday = () => {
    const currentToday = getTodayInTimezone(userTimezone)
    navigateToDate(currentToday)
  }

  const requireLogin = useCallback(() => {
    setAuthWarning(t('calendar.loginRequired'))
  }, [t])

  const handleTimezoneChange = async (event) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    const nextTimezone = event.target.value
    if (!user?.id || !nextTimezone || nextTimezone === userTimezone) return

    setTimezoneSaving(true)
    setTimezoneError('')
    setTimezoneNotice('')
    try {
      const updatedUser = await languageService.updateUserTimezone(user.id, nextTimezone)
      if (updatedUser) {
        syncUser(updatedUser)
      }
      setTimezoneNotice(t('calendar.timezoneUpdated', { timezone: nextTimezone }))
      triggerCalendarRefresh()
    } catch (err) {
      setTimezoneError(parseApiError(err, 'calendar.timezoneError').message)
    } finally {
      setTimezoneSaving(false)
    }
  }

  const openCreateModal = (dateOverride) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setModalMode('create')
    setEditingEvent(null)
    setModalError('')
    if (dateOverride) {
      setSelectedDate(dateOverride)
    }
    setModalOpen(true)
  }

  const openEditModal = (evt) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setModalMode('edit')
    setEditingEvent(evt)
    setModalError('')
    setModalOpen(true)
  }

  const handleSubmitEventModal = async (payload) => {
    setModalSubmitting(true)
    setModalError('')
    try {
      let savedEvent
      if (modalMode === 'edit' && editingEvent) {
        savedEvent = await calendarService.updateEvent(editingEvent.id, payload)
      } else {
        savedEvent = await calendarService.createEvent(payload)
      }
      setModalOpen(false)
      setEditingEvent(null)
      if (savedEvent?.event_date) {
        navigateToDate(savedEvent.event_date)
      }
      triggerCalendarRefresh()
    } catch (err) {
      setModalError(parseApiError(err, 'calendar.saveError').message)
    } finally {
      setModalSubmitting(false)
    }
  }

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    setDeleteError('')
    try {
      await calendarService.deleteEvent(deleteTarget.id)
      setDeleteTarget(null)
      triggerCalendarRefresh()
    } catch (err) {
      setDeleteError(parseApiError(err, 'calendar.deleteError').message)
    } finally {
      setDeleting(false)
    }
  }

  const handleExtractFromMeeting = async (meetingId) => {
    if (!isAuthenticated) {
      requireLogin()
      return null
    }
    setExtractingSuggestions(true)
    try {
      const result = await calendarService.extractMeetingSuggestions(meetingId)
      triggerCalendarRefresh()
      return result
    } catch (err) {
      throw new Error(parseApiError(err, 'calendar.extractError').message)
    } finally {
      setExtractingSuggestions(false)
    }
  }

  const handleConfirmSuggestion = async (suggestionId, payload) => {
    if (!isAuthenticated) {
      requireLogin()
      return null
    }
    try {
      const result = await calendarService.confirmSuggestion(suggestionId, payload)
      if (result?.calendar_event?.event_date) {
        navigateToDate(result.calendar_event.event_date)
      }
      triggerCalendarRefresh()
      return result
    } catch (err) {
      throw new Error(parseApiError(err, 'calendar.confirmError').message)
    }
  }

  const handleRejectSuggestion = async (suggestionId) => {
    if (!isAuthenticated) {
      requireLogin()
      return null
    }
    try {
      const result = await calendarService.rejectSuggestion(suggestionId)
      triggerCalendarRefresh()
      return result
    } catch (err) {
      throw new Error(parseApiError(err, 'calendar.rejectError').message)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header & Timezone Bar */}
      <Card variant="featured" padding="p-5">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
                <CalendarDays className="h-5 w-5" />
              </div>
              <h2 className="font-display text-xl font-bold tracking-tight text-white sm:text-2xl">
                {t('calendar.title')}
              </h2>
            </div>
            <p className="mt-1.5 text-sm text-slate-400">
              {t('calendar.subtitle')}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 rounded-xl border border-white/12 bg-white/[0.05] px-3 py-1.5">
              <Globe className="h-4 w-4 text-cyan-400" />
              <label htmlFor="calendar-user-timezone" className="text-xs font-medium text-slate-300">
                {t('calendar.timezoneLabel')}
              </label>
              <select
                id="calendar-user-timezone"
                value={userTimezone}
                onChange={handleTimezoneChange}
                disabled={timezoneSaving}
                className="rounded-lg border border-white/12 bg-[#0B1228] px-2 py-1 text-xs font-medium text-slate-100 focus:border-cyan-400/70 focus:outline-none"
              >
                {timezoneOptions.map((tz) => (
                  <option key={tz} value={tz} className="bg-[#0B1228] text-slate-100">
                    {tz}
                  </option>
                ))}
              </select>
            </div>

            <Button type="button" onClick={() => openCreateModal(selectedDate)}>
              <CalendarPlus className="h-4 w-4" />
              {t('calendar.newEvent')}
            </Button>
          </div>
        </div>
      </Card>

      {timezoneNotice && (
        <div className="rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-4 py-2.5 text-xs font-medium text-emerald-200">
          {timezoneNotice}
        </div>
      )}

      {(authWarning || timezoneError || monthError) && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-4 py-3 text-sm text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <div className="flex-1">
            <p>{authWarning || timezoneError || monthError}</p>
          </div>
          {monthError && (
            <Button type="button" variant="secondary" size="sm" onClick={triggerCalendarRefresh}>
              <RefreshCw className="h-3.5 w-3.5" />
              {t('common.retry')}
            </Button>
          )}
        </div>
      )}

      {/* Main Calendar + Selected Date Panel */}
      <div className="grid gap-6 xl:grid-cols-12">
        <div className="space-y-4 xl:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex flex-wrap rounded-xl border border-white/12 bg-white/[0.04] p-1">
              {MONTH_STATUS_FILTERS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setMonthStatusFilter(opt.value)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    monthStatusFilter === opt.value
                      ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white shadow-sm'
                      : 'text-slate-400 hover:bg-white/[0.06] hover:text-white'
                  }`}
                >
                  {t(opt.labelKey)}
                </button>
              ))}
            </div>

            <span className="text-xs text-slate-400">
              {t('calendar.showingEventsIn', {
                count: monthEvents.length,
                month: monthRange.monthLabel,
              })}
            </span>
          </div>

          <CalendarGrid
            year={viewYear}
            monthIndex={viewMonthIndex}
            selectedDate={selectedDate}
            todayDate={todayDate}
            eventsByDate={eventsByDate}
            loading={monthLoading}
            onPrevMonth={handlePrevMonth}
            onNextMonth={handleNextMonth}
            onGoToday={handleGoToday}
            onSelectDate={setSelectedDate}
          />
        </div>

        {/* Selected Date Events Sidebar */}
        <div className="xl:col-span-4">
          <Card
            title={formatSelectedDateHeading(selectedDate, uiLanguage, t)}
            subtitle={t('calendar.eventsScheduled', { count: selectedDateEvents.length })}
            actions={
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => openCreateModal(selectedDate)}
              >
                <CalendarPlus className="h-3.5 w-3.5 text-cyan-300" />
                {t('common.add')}
              </Button>
            }
          >
            {monthLoading && selectedDateEvents.length === 0 ? (
              <div className="space-y-3">
                {[1, 2].map((idx) => (
                  <div key={idx} className="mm-shimmer h-24 rounded-xl" />
                ))}
              </div>
            ) : selectedDateEvents.length === 0 ? (
              <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
                <IllustrationImage
                  src={emptyCalendarImg}
                  alt={t('calendar.noEventsTitle')}
                  className="mx-auto h-24 w-auto"
                  fallbackClassName="mx-auto h-14 w-14"
                />
                <p className="mt-3 text-sm font-medium text-white">
                  {t('calendar.noEventsTitle')}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {t('calendar.noEventsBody', { date: selectedDate })}
                </p>
                <div className="mt-4">
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => openCreateModal(selectedDate)}
                  >
                    <CalendarPlus className="h-3.5 w-3.5" />
                    {t('calendar.scheduleEvent')}
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                {selectedDateEvents.map((evt) => {
                  const statusMeta = getEventStatusBadgeMeta(evt.status, t)
                  return (
                    <div
                      key={evt.id}
                      className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-3.5 transition-colors hover:border-white/18"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h4 dir="auto" className="truncate text-sm font-semibold text-white">
                            {evt.title}
                          </h4>
                          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                            <span className="inline-flex items-center gap-1">
                              <Clock className="h-3 w-3 text-cyan-300" />
                              {formatTimeDisplay(evt.start_time, uiLanguage)} –{' '}
                              {formatTimeDisplay(evt.end_time, uiLanguage)}
                            </span>
                            <span className="rounded border border-white/10 bg-white/[0.05] px-1.5 py-0.5 text-[11px] font-medium text-slate-300">
                              {evt.timezone || 'UTC'}
                            </span>
                          </div>
                        </div>

                        <StatusBadge tone={statusMeta.tone} dot>
                          {statusMeta.label}
                        </StatusBadge>
                      </div>

                      {evt.description && (
                        <div className="mt-2 text-xs leading-relaxed text-slate-300">
                          <FormattedContent content={evt.description} size="sm" />
                        </div>
                      )}

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] pt-2.5">
                        {evt.meeting_id ? (
                          <Link
                            to={`/meetings/${evt.meeting_id}`}
                            className="inline-flex items-center gap-1 text-xs font-medium text-cyan-300 hover:text-cyan-200"
                          >
                            {t('common.meetingNumber', { id: evt.meeting_id })}
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        ) : (
                          <span className="text-[11px] text-slate-500">
                            {t('calendar.standaloneEvent')}
                          </span>
                        )}

                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openEditModal(evt)}
                            aria-label={t('calendar.editAria', { title: evt.title })}
                            className="inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/[0.05] px-2 py-1 text-xs font-medium text-slate-200 transition-colors hover:bg-white/[0.1] hover:text-cyan-200"
                          >
                            <Edit3 className="h-3 w-3" />
                            {t('common.edit')}
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              if (!isAuthenticated) {
                                requireLogin()
                                return
                              }
                              setDeleteError('')
                              setDeleteTarget(evt)
                            }}
                            aria-label={t('calendar.deleteAria', { title: evt.title })}
                            className="inline-flex items-center gap-1 rounded-lg border border-rose-400/30 bg-rose-500/10 px-2 py-1 text-xs font-medium text-rose-300 transition-colors hover:bg-rose-500/20"
                          >
                            <Trash2 className="h-3 w-3" />
                            {t('common.delete')}
                          </button>
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </Card>
        </div>
      </div>

      {/* Upcoming Meetings */}
      <UpcomingMeetingsList
        events={upcomingEvents}
        loading={upcomingLoading}
        error={upcomingError}
        onRetry={loadUpcomingEvents}
        onSelectDate={navigateToDate}
      />

      {/* AI Meeting Suggestions */}
      <MeetingSuggestionsSection
        suggestions={suggestions}
        meetings={meetings}
        statusFilter={suggestionFilter}
        userTimezone={userTimezone}
        todayDate={todayDate}
        loading={suggestionsLoading}
        extracting={extractingSuggestions}
        error={suggestionsError}
        onChangeFilter={setSuggestionFilter}
        onRefresh={loadSuggestions}
        onExtractFromMeeting={handleExtractFromMeeting}
        onConfirmSuggestion={handleConfirmSuggestion}
        onRejectSuggestion={handleRejectSuggestion}
      />

      {/* Create / Edit Calendar Event Modal */}
      <CalendarEventModal
        open={modalOpen}
        mode={modalMode}
        initialEvent={editingEvent}
        defaultDate={selectedDate}
        defaultTimezone={userTimezone}
        meetings={meetings}
        submitting={modalSubmitting}
        apiError={modalError}
        onClose={() => {
          if (!modalSubmitting) {
            setModalOpen(false)
            setEditingEvent(null)
          }
        }}
        onSubmit={handleSubmitEventModal}
      />

      {/* Delete Confirmation Dialog */}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={t('calendar.deleteTitle')}
        description={
          deleteTarget
            ? t('calendar.deleteDescription', {
                title: deleteTarget.title,
                date: deleteTarget.event_date,
              })
            : ''
        }
        confirmLabel={t('calendar.deleteConfirm')}
        loading={deleting}
        error={deleteError}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) {
            setDeleteTarget(null)
            setDeleteError('')
          }
        }}
      />
    </div>
  )
}
