import { useEffect, useState } from 'react'
import { AlarmClock, X } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from '../common/Button'
import { InputField } from '../common/InputField'
import {
  getSupportedTimezones,
  splitLocalDateTime,
} from '../../utils/calendarUtils'

const REMINDER_TYPE_OPTIONS = [
  { value: 'custom', labelKey: 'notifications.reminders.types.custom' },
  { value: 'upcoming_meeting', labelKey: 'notifications.reminders.types.upcoming_meeting' },
  { value: 'action_item', labelKey: 'notifications.reminders.types.action_item' },
  { value: 'task_deadline', labelKey: 'notifications.reminders.types.task_deadline' },
  { value: 'overdue_task', labelKey: 'notifications.reminders.types.overdue_task' },
  { value: 'follow_up', labelKey: 'notifications.reminders.types.follow_up' },
  { value: 'next_meeting', labelKey: 'notifications.reminders.types.next_meeting' },
]

const REMINDER_STATUS_OPTIONS = [
  { value: 'pending', labelKey: 'notifications.reminders.statuses.pending' },
  { value: 'sent', labelKey: 'notifications.reminders.statuses.sent' },
  { value: 'completed', labelKey: 'notifications.reminders.statuses.completed' },
  { value: 'failed', labelKey: 'notifications.reminders.statuses.failed' },
]

export function ReminderModal({
  open,
  mode = 'create',
  initialReminder = null,
  prefillData = null,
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
  const [message, setMessage] = useState('')
  const [reminderType, setReminderType] = useState('custom')
  const [remindDate, setRemindDate] = useState(defaultDate || '')
  const [remindTime, setRemindTime] = useState('09:00')
  const [timezone, setTimezone] = useState(defaultTimezone || 'UTC')
  const [status, setStatus] = useState('pending')
  const [meetingId, setMeetingId] = useState('')
  const [followUpId, setFollowUpId] = useState('')
  const [validationError, setValidationError] = useState('')

  const timezones = getSupportedTimezones(timezone || defaultTimezone)

  useEffect(() => {
    if (!open) return
    setValidationError('')
    if (mode === 'edit' && initialReminder) {
      const split = splitLocalDateTime(initialReminder.remind_at_local)
      setTitle(initialReminder.title || '')
      setMessage(initialReminder.message || '')
      setReminderType(initialReminder.reminder_type || 'custom')
      setRemindDate(split.dateStr || defaultDate || '')
      setRemindTime(split.timeStr || '09:00')
      setTimezone(initialReminder.timezone || defaultTimezone || 'UTC')
      setStatus(initialReminder.status || 'pending')
      setMeetingId(initialReminder.meeting_id ? String(initialReminder.meeting_id) : '')
      setFollowUpId(initialReminder.follow_up_id ? String(initialReminder.follow_up_id) : '')
    } else if (prefillData) {
      setTitle(prefillData.title || '')
      setMessage(prefillData.message || '')
      setReminderType(prefillData.reminder_type || 'follow_up')
      setRemindDate(prefillData.remind_date || defaultDate || '')
      setRemindTime(prefillData.remind_time || '09:00')
      setTimezone(prefillData.timezone || defaultTimezone || 'UTC')
      setStatus('pending')
      setMeetingId(prefillData.meeting_id ? String(prefillData.meeting_id) : '')
      setFollowUpId(prefillData.follow_up_id ? String(prefillData.follow_up_id) : '')
    } else {
      setTitle('')
      setMessage('')
      setReminderType('custom')
      setRemindDate(defaultDate || '')
      setRemindTime('09:00')
      setTimezone(defaultTimezone || 'UTC')
      setStatus('pending')
      setMeetingId('')
      setFollowUpId('')
    }
  }, [open, mode, initialReminder, prefillData, defaultDate, defaultTimezone])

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

  if (!open) return null

  const handleFormSubmit = async (event) => {
    event.preventDefault()
    setValidationError('')

    const trimmedTitle = title.trim()
    const trimmedMessage = message.trim()
    if (!trimmedTitle) {
      setValidationError(t('notifications.reminders.modal.titleRequiredError'))
      return
    }
    if (!trimmedMessage) {
      setValidationError(t('notifications.reminders.modal.messageRequiredError'))
      return
    }
    if (!remindDate || !/^\d{4}-\d{2}-\d{2}$/.test(remindDate)) {
      setValidationError(t('notifications.reminders.modal.validDateError'))
      return
    }
    if (!remindTime || !/^\d{2}:\d{2}/.test(remindTime)) {
      setValidationError(t('notifications.reminders.modal.validTimeError'))
      return
    }

    const remindAt = `${remindDate} ${remindTime.slice(0, 5)}:00`

    if (mode === 'edit') {
      await onSubmit?.({
        title: trimmedTitle,
        message: trimmedMessage,
        remind_at: remindAt,
        timezone: timezone || defaultTimezone || 'UTC',
        status,
      })
      return
    }

    const payload = {
      reminder_type: reminderType,
      title: trimmedTitle,
      message: trimmedMessage,
      remind_at: remindAt,
      timezone: timezone || defaultTimezone || 'UTC',
    }
    if (meetingId) {
      payload.meeting_id = Number(meetingId)
    }
    if (followUpId) {
      payload.follow_up_id = Number(followUpId)
    }

    await onSubmit?.(payload)
  }

  const displayError = validationError || apiError

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="reminder-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#030511]/75 p-4 backdrop-blur-md"
    >
      <div className="mm-scale-in mm-glass-card max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-white/15 p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-indigo-400/30 bg-indigo-500/15 text-indigo-300">
              <AlarmClock className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h3 id="reminder-modal-title" className="font-display text-base font-semibold text-white">
                {mode === 'edit'
                  ? t('notifications.reminders.modal.editTitle')
                  : t('notifications.reminders.modal.createTitle')}
              </h3>
              <p className="text-xs text-slate-400">
                {mode === 'edit'
                  ? t('notifications.reminders.modal.editSubtitle')
                  : t('notifications.reminders.modal.createSubtitle')}
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            aria-label={t('notifications.reminders.modal.closeAria')}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-white/10 hover:text-white disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleFormSubmit} className="mt-5 space-y-4">
          <InputField
            id="reminder-title"
            label={t('notifications.reminders.modal.titleLabel')}
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={t('notifications.reminders.modal.titlePlaceholder')}
            required
          />

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="reminder-type"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
              >
                {t('notifications.reminders.modal.typeLabel')}
              </label>
              <select
                id="reminder-type"
                value={reminderType}
                disabled={mode === 'edit'}
                onChange={(e) => setReminderType(e.target.value)}
                className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-55"
              >
                {REMINDER_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value} className="bg-[#0B1228] text-slate-100">
                    {t(opt.labelKey)}
                  </option>
                ))}
              </select>
            </div>

            {mode === 'edit' ? (
              <div>
                <label
                  htmlFor="reminder-status"
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
                >
                  {t('notifications.reminders.modal.statusLabel')}
                </label>
                <select
                  id="reminder-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                  className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  {REMINDER_STATUS_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value} className="bg-[#0B1228] text-slate-100">
                      {t(opt.labelKey)}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div>
                <label
                  htmlFor="reminder-meeting"
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
                >
                  {t('notifications.reminders.modal.relatedMeetingLabel')}
                </label>
                <select
                  id="reminder-meeting"
                  value={meetingId}
                  onChange={(e) => setMeetingId(e.target.value)}
                  className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
                >
                  <option value="" className="bg-[#0B1228] text-slate-100">
                    {t('notifications.reminders.modal.standaloneOption')}
                  </option>
                  {meetings.map((m) => (
                    <option key={m.id} value={String(m.id)} className="bg-[#0B1228] text-slate-100">
                      #{m.id} — {m.title}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <InputField
              id="reminder-date"
              label={t('notifications.reminders.modal.dateLabel')}
              type="date"
              value={remindDate}
              onChange={(e) => setRemindDate(e.target.value)}
              required
            />
            <InputField
              id="reminder-time"
              label={t('notifications.reminders.modal.timeLabel')}
              type="time"
              value={remindTime}
              onChange={(e) => setRemindTime(e.target.value)}
              required
            />
            <div>
              <label
                htmlFor="reminder-timezone"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
              >
                {t('notifications.reminders.modal.timezoneLabel')}
              </label>
              <select
                id="reminder-timezone"
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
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

          <div>
            <label
              htmlFor="reminder-message"
              className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-300"
            >
              {t('notifications.reminders.modal.messageLabel')}
            </label>
            <textarea
              id="reminder-message"
              rows={3}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder={t('notifications.reminders.modal.messagePlaceholder')}
              required
              className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            />
          </div>

          {displayError && (
            <div className="rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2.5 text-xs font-medium text-rose-200">
              {displayError}
            </div>
          )}

          <div className="flex items-center justify-end gap-2.5 border-t border-white/[0.08] pt-4">
            <Button type="button" variant="secondary" onClick={onClose} disabled={submitting}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={submitting}>
              {mode === 'edit'
                ? t('common.saveChanges')
                : t('notifications.reminders.modal.createSubmit')}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
