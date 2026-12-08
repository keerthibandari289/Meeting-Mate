import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Calendar as CalendarIcon, X } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from '../common/Button'
import { InputField } from '../common/InputField'
import {
  getSupportedTimezones,
  toTimeInputValue,
} from '../../utils/calendarUtils'

const EVENT_STATUS_OPTIONS = [
  { value: 'confirmed', labelKey: 'calendar.eventStatuses.confirmed' },
  { value: 'tentative', labelKey: 'calendar.eventStatuses.tentative' },
  { value: 'cancelled', labelKey: 'calendar.eventStatuses.cancelled' },
]

export function CalendarEventModal({
  open,
  mode = 'create',
  initialEvent = null,
  defaultDate = '',
  defaultTimezone = 'UTC',
  meetings = [],
  submitting = false,
  apiError = '',
  onClose,
  onSubmit,
}) {
  const { t } = useTranslation()
  const [title, setTitle] = useState('')
  const [eventDate, setEventDate] = useState(defaultDate || '')
  const [startTime, setStartTime] = useState('09:00')
  const [endTime, setEndTime] = useState('10:00')
  const [timezone, setTimezone] = useState(defaultTimezone || 'UTC')
  const [status, setStatus] = useState('confirmed')
  const [meetingId, setMeetingId] = useState('')
  const [description, setDescription] = useState('')
  const [validationError, setValidationError] = useState('')

  const timezones = getSupportedTimezones(timezone || defaultTimezone)

  useEffect(() => {
    if (!open) return
    setValidationError('')
    if (mode === 'edit' && initialEvent) {
      setTitle(initialEvent.title || '')
      setEventDate(initialEvent.event_date || '')
      setStartTime(toTimeInputValue(initialEvent.start_time) || '09:00')
      setEndTime(toTimeInputValue(initialEvent.end_time) || '10:00')
      setTimezone(initialEvent.timezone || defaultTimezone || 'UTC')
      setStatus(initialEvent.status || 'confirmed')
      setMeetingId(initialEvent.meeting_id ? String(initialEvent.meeting_id) : '')
      setDescription(initialEvent.description || '')
    } else {
      setTitle('')
      setEventDate(defaultDate || '')
      setStartTime('09:00')
      setEndTime('10:00')
      setTimezone(defaultTimezone || 'UTC')
      setStatus('confirmed')
      setMeetingId('')
      setDescription('')
    }
  }, [open, mode, initialEvent, defaultDate, defaultTimezone])

  useEffect(() => {
    if (!open) return undefined
    const handleKeyDown = (event) => {
      if (event.key === 'Escape' && !submitting) {
        onClose?.()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [open, submitting, onClose])

  useEffect(() => {
    if (!open || typeof document === 'undefined') return undefined

    const htmlEl = document.documentElement
    const bodyEl = document.body
    const mainScrollEl = document.querySelector('[data-app-scroll-container="true"]')

    const prevHtmlOverflow = htmlEl.style.overflow
    const prevBodyOverflow = bodyEl.style.overflow
    const prevMainOverflow = mainScrollEl ? mainScrollEl.style.overflow : ''

    htmlEl.style.overflow = 'hidden'
    bodyEl.style.overflow = 'hidden'
    if (mainScrollEl) {
      mainScrollEl.style.overflow = 'hidden'
    }

    return () => {
      htmlEl.style.overflow = prevHtmlOverflow
      bodyEl.style.overflow = prevBodyOverflow
      if (mainScrollEl) {
        mainScrollEl.style.overflow = prevMainOverflow
      }
    }
  }, [open])

  if (!open) return null

  const handleFormSubmit = async (event) => {
    event.preventDefault()
    setValidationError('')

    const trimmedTitle = title.trim()
    if (!trimmedTitle) {
      setValidationError(t('calendar.modal.titleRequiredError'))
      return
    }
    if (!eventDate || !/^\d{4}-\d{2}-\d{2}$/.test(eventDate)) {
      setValidationError(t('calendar.modal.validDateError'))
      return
    }
    if (!startTime || !endTime) {
      setValidationError(t('calendar.modal.timesRequiredError'))
      return
    }
    if (endTime <= startTime) {
      setValidationError(t('calendar.modal.endAfterStartError'))
      return
    }

    const payload = {
      title: trimmedTitle,
      event_date: eventDate,
      start_time: startTime,
      end_time: endTime,
      timezone: timezone || defaultTimezone || 'UTC',
      status,
      description: description.trim() || undefined,
    }

    if (mode === 'create' && meetingId) {
      payload.meeting_id = Number(meetingId)
    }

    await onSubmit?.(payload)
  }

  const displayError = validationError || apiError

  const modalMarkup = (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="calendar-event-modal-title"
      data-calendar-event-modal="true"
      className="fixed inset-0 z-[70] flex items-center justify-center overflow-hidden overscroll-contain bg-[#030511]/75 p-3 backdrop-blur-md sm:p-6"
    >
      <div className="mm-scale-in mm-glass-card mm-modal-panel flex w-full max-w-lg flex-col overflow-hidden rounded-2xl border border-white/15 shadow-2xl">
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-white/[0.08] px-5 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
              <CalendarIcon className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h3 id="calendar-event-modal-title" className="font-display text-base font-semibold text-white">
                {mode === 'edit' ? t('calendar.modal.editTitle') : t('calendar.modal.createTitle')}
              </h3>
              <p className="text-xs text-slate-400">
                {mode === 'edit'
                  ? t('calendar.modal.editSubtitle')
                  : t('calendar.modal.createSubtitle')}
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            aria-label={t('calendar.modal.closeAria')}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-white/10 hover:text-white disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleFormSubmit} className="flex min-h-0 flex-1 flex-col">
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-5 py-4 sm:px-6">
            <InputField
              id="calendar-event-title"
              label={t('calendar.modal.eventTitleLabel')}
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={t('calendar.modal.eventTitlePlaceholder')}
              required
            />

            <div className="grid gap-4 sm:grid-cols-3">
              <InputField
                id="calendar-event-date"
                label={t('calendar.modal.dateLabel')}
                type="date"
                value={eventDate}
                onChange={(e) => setEventDate(e.target.value)}
                required
              />
              <InputField
                id="calendar-event-start"
                label={t('calendar.modal.startLabel')}
                type="time"
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
                required
              />
              <InputField
                id="calendar-event-end"
                label={t('calendar.modal.endLabel')}
                type="time"
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
                required
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="calendar-event-status"
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
                >
                  {t('calendar.modal.statusLabel')}
                </label>
                <select
                  id="calendar-event-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                  className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  {EVENT_STATUS_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value} className="bg-[#0B1228] text-slate-100">
                      {t(opt.labelKey)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="calendar-event-timezone"
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
                >
                  {t('calendar.modal.timezoneLabel')}
                </label>
                <select
                  id="calendar-event-timezone"
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  {timezones.map((tz) => (
                    <option key={tz} value={tz} className="bg-[#0B1228] text-slate-100">
                      {tz}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {mode === 'create' ? (
              <div>
                <label
                  htmlFor="calendar-event-meeting"
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
                >
                  {t('calendar.modal.relatedMeetingLabel')}
                </label>
                <select
                  id="calendar-event-meeting"
                  value={meetingId}
                  onChange={(e) => setMeetingId(e.target.value)}
                  className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  <option value="" className="bg-[#0B1228] text-slate-100">
                    {t('calendar.modal.standaloneOption')}
                  </option>
                  {meetings.map((m) => (
                    <option key={m.id} value={String(m.id)} className="bg-[#0B1228] text-slate-100">
                      #{m.id} — {m.title}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              initialEvent?.meeting_id && (
                <p className="rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2 text-xs text-slate-300">
                  {t('calendar.modal.linkedMeeting', { id: initialEvent.meeting_id })}
                </p>
              )
            )}

            <div>
              <label
                htmlFor="calendar-event-description"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
              >
                {t('calendar.modal.descriptionLabel')}
              </label>
              <textarea
                id="calendar-event-description"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder={t('calendar.modal.descriptionPlaceholder')}
                className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
              />
            </div>

            {displayError && (
              <div className="rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2.5 text-xs font-medium text-rose-200">
                {displayError}
              </div>
            )}
          </div>

          <div className="flex shrink-0 items-center justify-end gap-2.5 border-t border-white/[0.08] bg-[#0B1228]/60 px-5 py-3.5 sm:px-6">
            <Button type="button" variant="secondary" onClick={onClose} disabled={submitting}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={submitting}>
              {mode === 'edit' ? t('common.saveChanges') : t('calendar.modal.createSubmit')}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )

  return typeof document !== 'undefined' && document.body
    ? createPortal(modalMarkup, document.body)
    : modalMarkup
}
