import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  CalendarPlus,
  Check,
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  Sparkles,
  X,
} from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'
import { InputField } from '../common/InputField'
import { StatusBadge } from '../common/StatusBadge'
import {
  addOneHourToTime,
  formatShortDate,
  formatTimeDisplay,
  getSuggestionStatusBadgeMeta,
  getSupportedTimezones,
  toTimeInputValue,
} from '../../utils/calendarUtils'

const STATUS_FILTERS = [
  { value: 'all', labelKey: 'calendar.suggestions.filters.all' },
  { value: 'pending', labelKey: 'calendar.suggestions.filters.pending' },
  { value: 'confirmed', labelKey: 'calendar.suggestions.filters.confirmed' },
  { value: 'rejected', labelKey: 'calendar.suggestions.filters.rejected' },
]

export function MeetingSuggestionsSection({
  suggestions = [],
  meetings = [],
  statusFilter = 'all',
  userTimezone = 'UTC',
  todayDate = '',
  loading = false,
  extracting = false,
  error = '',
  onChangeFilter,
  onRefresh,
  onExtractFromMeeting,
  onConfirmSuggestion,
  onRejectSuggestion,
}) {
  const { t, uiLanguage } = useTranslation()
  const [selectedMeetingId, setSelectedMeetingId] = useState('')
  const [extractFeedback, setExtractFeedback] = useState('')
  const [activeConfirmId, setActiveConfirmId] = useState(null)
  const [confirmForm, setConfirmForm] = useState({
    title: '',
    event_date: '',
    start_time: '09:00',
    end_time: '10:00',
    timezone: userTimezone || 'UTC',
    description: '',
  })
  const [actionError, setActionError] = useState('')
  const [busySuggestionId, setBusySuggestionId] = useState(null)

  const timezones = getSupportedTimezones(confirmForm.timezone || userTimezone)

  const openConfirmEditor = (suggestion) => {
    setActionError('')
    const parsedTime = toTimeInputValue(suggestion.suggested_time) || '09:00'
    setActiveConfirmId(suggestion.id)
    setConfirmForm({
      title: suggestion.title || '',
      event_date: suggestion.suggested_date || todayDate || '',
      start_time: parsedTime,
      end_time: addOneHourToTime(parsedTime),
      timezone: userTimezone || 'UTC',
      description: suggestion.reason || '',
    })
  }

  const handleConfirmSubmit = async (event, suggestionId) => {
    event.preventDefault()
    setActionError('')

    if (!confirmForm.event_date || !/^\d{4}-\d{2}-\d{2}$/.test(confirmForm.event_date)) {
      setActionError(t('calendar.suggestions.validDateError'))
      return
    }
    if (!confirmForm.start_time || !confirmForm.end_time) {
      setActionError(t('calendar.suggestions.timesRequiredError'))
      return
    }
    if (confirmForm.end_time <= confirmForm.start_time) {
      setActionError(t('calendar.suggestions.endAfterStartError'))
      return
    }

    setBusySuggestionId(suggestionId)
    try {
      await onConfirmSuggestion?.(suggestionId, {
        title: confirmForm.title.trim() || undefined,
        event_date: confirmForm.event_date,
        start_time: confirmForm.start_time,
        end_time: confirmForm.end_time,
        timezone: confirmForm.timezone || userTimezone || 'UTC',
        description: confirmForm.description.trim() || undefined,
      })
      setActiveConfirmId(null)
    } catch (err) {
      setActionError(err?.message || t('calendar.suggestions.confirmFailedError'))
    } finally {
      setBusySuggestionId(null)
    }
  }

  const handleReject = async (suggestionId) => {
    setActionError('')
    setBusySuggestionId(suggestionId)
    try {
      await onRejectSuggestion?.(suggestionId)
      if (activeConfirmId === suggestionId) {
        setActiveConfirmId(null)
      }
    } catch (err) {
      setActionError(err?.message || t('calendar.suggestions.rejectFailedError'))
    } finally {
      setBusySuggestionId(null)
    }
  }

  const handleExtractClick = async () => {
    if (!selectedMeetingId) return
    setActionError('')
    setExtractFeedback('')
    try {
      const result = await onExtractFromMeeting?.(Number(selectedMeetingId))
      const count = result?.count ?? result?.suggestions?.length ?? 0
      setExtractFeedback(
        count > 0
          ? t('calendar.suggestions.extractedFeedback', { count })
          : t('calendar.suggestions.extractedNone')
      )
    } catch (err) {
      setActionError(err?.message || t('calendar.suggestions.extractFailedError'))
    }
  }

  return (
    <Card
      title={t('calendar.suggestions.title')}
      subtitle={t('calendar.suggestions.subtitle')}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-white/10 bg-white/[0.04] p-0.5">
            {STATUS_FILTERS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => onChangeFilter?.(opt.value)}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                  statusFilter === opt.value
                    ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white shadow-sm'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {t(opt.labelKey)}
              </button>
            ))}
          </div>
          {onRefresh && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={onRefresh}
              disabled={loading}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              {t('common.refresh')}
            </Button>
          )}
        </div>
      }
    >
      {meetings.length > 0 && (
        <div className="mb-4 flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-[#080E23]/75 p-3 sm:flex-row sm:items-center">
          <div className="flex-1">
            <label htmlFor="extract-suggestion-meeting" className="sr-only">
              {t('calendar.suggestions.extractLabel')}
            </label>
            <select
              id="extract-suggestion-meeting"
              value={selectedMeetingId}
              onChange={(e) => setSelectedMeetingId(e.target.value)}
              className="w-full rounded-xl border border-white/12 bg-[#0B1228] px-3 py-2 text-xs text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            >
              <option value="" className="bg-[#0B1228] text-slate-100">
                {t('calendar.suggestions.extractPlaceholder')}
              </option>
              {meetings.map((m) => (
                <option key={m.id} value={String(m.id)} className="bg-[#0B1228] text-slate-100">
                  #{m.id} — {m.title}
                </option>
              ))}
            </select>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={handleExtractClick}
            loading={extracting}
            disabled={!selectedMeetingId || extracting}
          >
            <Sparkles className="h-3.5 w-3.5 text-cyan-300" />
            {t('calendar.suggestions.extractButton')}
          </Button>
        </div>
      )}

      {extractFeedback && (
        <div className="mb-4 rounded-xl border border-cyan-400/30 bg-cyan-500/12 px-3 py-2 text-xs font-medium text-cyan-200">
          {extractFeedback}
        </div>
      )}

      {(error || actionError) && (
        <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3 py-2.5 text-xs text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <span>{actionError || error}</span>
        </div>
      )}

      {loading && suggestions.length === 0 ? (
        <div className="space-y-3">
          {[1, 2].map((item) => (
            <div key={item} className="mm-shimmer h-24 rounded-xl" />
          ))}
        </div>
      ) : suggestions.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
          <Sparkles className="mx-auto h-7 w-7 text-indigo-300" />
          <p className="mt-2 text-sm font-medium text-slate-200">
            {statusFilter === 'all'
              ? t('calendar.suggestions.emptyAll')
              : t('calendar.suggestions.emptyFiltered', {
                  status: t(`calendar.suggestions.filters.${statusFilter}`),
                })}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('calendar.suggestions.emptyHint')}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {suggestions.map((suggestion) => {
            const badgeMeta = getSuggestionStatusBadgeMeta(suggestion.approval_status, t)
            const isEditingConfirm = activeConfirmId === suggestion.id
            const isBusy = busySuggestionId === suggestion.id

            return (
              <div
                key={suggestion.id}
                className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4 transition-colors hover:border-white/18"
              >
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 dir="auto" className="text-sm font-semibold text-white">
                        <FormattedContent content={suggestion.title} inline size="sm" />
                      </h4>
                      <StatusBadge tone={badgeMeta.tone} dot>
                        {badgeMeta.label}
                      </StatusBadge>
                      <StatusBadge
                        tone={suggestion.is_confirmed_in_transcript ? 'blue' : 'slate'}
                      >
                        {suggestion.is_confirmed_in_transcript
                          ? t('calendar.suggestions.mentionedConfirmed')
                          : t('calendar.suggestions.needsConfirmation')}
                      </StatusBadge>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                      <span>
                        {t('calendar.suggestions.suggestedDate')}{' '}
                        <strong className="font-medium text-slate-200">
                          {suggestion.suggested_date
                            ? formatShortDate(suggestion.suggested_date, uiLanguage, t)
                            : t('common.notSpecified')}
                        </strong>
                      </span>
                      <span>
                        {t('calendar.suggestions.suggestedTime')}{' '}
                        <strong className="font-medium text-slate-200">
                          {suggestion.suggested_time
                            ? formatTimeDisplay(suggestion.suggested_time, uiLanguage)
                            : t('common.notSpecified')}
                        </strong>
                      </span>
                      <Link
                        to={`/meetings/${suggestion.meeting_id}`}
                        className="inline-flex items-center gap-1 font-medium text-cyan-300 hover:text-cyan-200"
                      >
                        {t('calendar.suggestions.sourceMeeting', { id: suggestion.meeting_id })}
                        <ExternalLink className="h-3 w-3" />
                      </Link>
                    </div>

                    {suggestion.reason && (
                      <div dir="auto" className="text-xs leading-relaxed text-slate-300">
                        <span className="font-medium text-slate-200">
                          {t('calendar.suggestions.reason')}
                        </span>{' '}
                        <FormattedContent content={suggestion.reason} inline size="sm" />
                      </div>
                    )}

                    {suggestion.approval_status === 'confirmed' && suggestion.calendar_event_id && (
                      <p className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-300">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {t('calendar.suggestions.addedToCalendar', {
                          id: suggestion.calendar_event_id,
                        })}
                      </p>
                    )}
                  </div>

                  {suggestion.approval_status === 'pending' && !isEditingConfirm && (
                    <div className="flex shrink-0 items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => openConfirmEditor(suggestion)}
                        disabled={isBusy}
                      >
                        <CalendarPlus className="h-3.5 w-3.5" />
                        {t('calendar.suggestions.confirmSchedule')}
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => handleReject(suggestion.id)}
                        loading={isBusy}
                        disabled={isBusy}
                      >
                        <X className="h-3.5 w-3.5" />
                        {t('calendar.suggestions.reject')}
                      </Button>
                    </div>
                  )}
                </div>

                {isEditingConfirm && (
                  <form
                    onSubmit={(e) => handleConfirmSubmit(e, suggestion.id)}
                    className="mm-scale-in mt-4 space-y-3 rounded-xl border border-cyan-400/30 bg-indigo-500/10 p-3.5"
                  >
                    <p className="text-xs font-semibold text-white">
                      {t('calendar.suggestions.confirmFormHeading')}
                    </p>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <InputField
                        id={`confirm-title-${suggestion.id}`}
                        label={t('calendar.suggestions.eventTitleLabel')}
                        type="text"
                        value={confirmForm.title}
                        onChange={(e) =>
                          setConfirmForm((prev) => ({ ...prev, title: e.target.value }))
                        }
                        required
                      />
                      <div>
                        <label
                          htmlFor={`confirm-tz-${suggestion.id}`}
                          className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
                        >
                          {t('calendar.suggestions.timezoneLabel')}
                        </label>
                        <select
                          id={`confirm-tz-${suggestion.id}`}
                          value={confirmForm.timezone}
                          onChange={(e) =>
                            setConfirmForm((prev) => ({ ...prev, timezone: e.target.value }))
                          }
                          className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3 py-2.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                        >
                          {timezones.map((tz) => (
                            <option key={tz} value={tz} className="bg-[#0B1228] text-slate-100">
                              {tz}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-3">
                      <InputField
                        id={`confirm-date-${suggestion.id}`}
                        label={t('calendar.suggestions.eventDateLabel')}
                        type="date"
                        value={confirmForm.event_date}
                        onChange={(e) =>
                          setConfirmForm((prev) => ({ ...prev, event_date: e.target.value }))
                        }
                        required
                      />
                      <InputField
                        id={`confirm-start-${suggestion.id}`}
                        label={t('calendar.suggestions.startTimeLabel')}
                        type="time"
                        value={confirmForm.start_time}
                        onChange={(e) =>
                          setConfirmForm((prev) => ({ ...prev, start_time: e.target.value }))
                        }
                        required
                      />
                      <InputField
                        id={`confirm-end-${suggestion.id}`}
                        label={t('calendar.suggestions.endTimeLabel')}
                        type="time"
                        value={confirmForm.end_time}
                        onChange={(e) =>
                          setConfirmForm((prev) => ({ ...prev, end_time: e.target.value }))
                        }
                        required
                      />
                    </div>

                    <div className="flex items-center justify-end gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => setActiveConfirmId(null)}
                        disabled={isBusy}
                      >
                        {t('common.cancel')}
                      </Button>
                      <Button type="submit" size="sm" loading={isBusy}>
                        <Check className="h-3.5 w-3.5" />
                        {t('calendar.suggestions.confirmEvent')}
                      </Button>
                    </div>
                  </form>
                )}
              </div>
            )
          })}
        </div>
      )}
    </Card>
  )
}
