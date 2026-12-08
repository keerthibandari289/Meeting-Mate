import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlarmClock,
  AlertCircle,
  Check,
  Clock,
  Edit3,
  ExternalLink,
  Play,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'
import { StatusBadge } from '../common/StatusBadge'
import {
  formatUtcTimestampInTimezone,
  getReminderStatusMeta,
  getReminderTypeLabel,
} from '../../utils/calendarUtils'

const STATUS_FILTERS = [
  { value: 'all', labelKey: 'notifications.reminders.filters.all' },
  { value: 'pending', labelKey: 'notifications.reminders.filters.pending' },
  { value: 'sent', labelKey: 'notifications.reminders.filters.sent' },
  { value: 'completed', labelKey: 'notifications.reminders.filters.completed' },
  { value: 'failed', labelKey: 'notifications.reminders.filters.failed' },
]

export function RemindersSection({
  reminders = [],
  meetings = [],
  statusFilter = 'all',
  userTimezone = 'UTC',
  loading = false,
  syncing = false,
  processingDue = false,
  busyReminderId = null,
  error = '',
  actionFeedback = '',
  onChangeStatusFilter,
  onRefresh,
  onCreateClick,
  onEditClick,
  onCompleteReminder,
  onDeleteClick,
  onSyncMeeting,
  onProcessDue,
}) {
  const { t, uiLanguage } = useTranslation()
  const [selectedMeetingId, setSelectedMeetingId] = useState('')

  const handleSync = async () => {
    if (!selectedMeetingId) return
    await onSyncMeeting?.(Number(selectedMeetingId))
  }

  return (
    <Card
      title={t('notifications.reminders.title')}
      subtitle={t('notifications.reminders.subtitle', { timezone: userTimezone })}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onProcessDue}
            loading={processingDue}
            disabled={processingDue}
          >
            <Play className="h-3.5 w-3.5 text-cyan-300" />
            {t('notifications.reminders.checkDue')}
          </Button>
          <Button type="button" size="sm" onClick={onCreateClick}>
            <Plus className="h-3.5 w-3.5" />
            {t('notifications.reminders.newReminder')}
          </Button>
        </div>
      }
    >
      <div className="mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div className="inline-flex flex-wrap rounded-xl border border-white/10 bg-white/[0.04] p-0.5">
          {STATUS_FILTERS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => onChangeStatusFilter?.(opt.value)}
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

      {meetings.length > 0 && (
        <div className="mb-4 flex flex-col gap-2 rounded-xl border border-white/[0.08] bg-[#080E23]/75 p-3 sm:flex-row sm:items-center">
          <div className="flex-1">
            <label htmlFor="sync-reminders-meeting" className="sr-only">
              {t('notifications.reminders.syncLabel')}
            </label>
            <select
              id="sync-reminders-meeting"
              value={selectedMeetingId}
              onChange={(e) => setSelectedMeetingId(e.target.value)}
              className="w-full rounded-xl border border-white/12 bg-[#0B1228] px-3 py-2 text-xs text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            >
              <option value="" className="bg-[#0B1228] text-slate-100">
                {t('notifications.reminders.syncPlaceholder')}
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
            onClick={handleSync}
            loading={syncing}
            disabled={!selectedMeetingId || syncing}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
            {t('notifications.reminders.syncButton')}
          </Button>
        </div>
      )}

      {actionFeedback && (
        <div className="mb-4 rounded-xl border border-cyan-400/30 bg-cyan-500/12 px-3 py-2 text-xs font-medium text-cyan-200">
          {actionFeedback}
        </div>
      )}

      {error && (
        <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3 py-2.5 text-xs text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <span>{error}</span>
        </div>
      )}

      {loading && reminders.length === 0 ? (
        <div className="space-y-3">
          {[1, 2, 3].map((item) => (
            <div key={item} className="mm-shimmer h-24 rounded-xl" />
          ))}
        </div>
      ) : reminders.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-10 text-center">
          <AlarmClock className="mx-auto h-7 w-7 text-indigo-300" />
          <p className="mt-2 text-sm font-medium text-slate-200">
            {statusFilter === 'all'
              ? t('notifications.reminders.emptyAll')
              : t('notifications.reminders.emptyFiltered', {
                  status: t(`notifications.reminders.filters.${statusFilter}`),
                })}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('notifications.reminders.emptyHint')}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {reminders.map((rem) => {
            const statusMeta = getReminderStatusMeta(rem.status, t)
            const isBusy = busyReminderId === rem.id

            return (
              <div
                key={rem.id}
                className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4 transition-colors hover:border-white/18"
              >
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 dir="auto" className="text-sm font-semibold text-white">
                        <FormattedContent content={rem.title} inline size="sm" />
                      </h4>
                      <StatusBadge tone={statusMeta.tone} dot>
                        {statusMeta.label}
                      </StatusBadge>
                      <StatusBadge tone="slate">
                        {getReminderTypeLabel(rem.reminder_type, t)}
                      </StatusBadge>
                    </div>

                    <div className="text-sm text-slate-300">
                      <FormattedContent content={rem.message} size="sm" />
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3 text-cyan-300" />
                        {t('notifications.reminders.scheduled')}{' '}
                        <strong className="font-medium text-slate-200">
                          {formatUtcTimestampInTimezone(
                            rem.remind_at_utc,
                            userTimezone,
                            uiLanguage,
                            t
                          )}
                        </strong>
                      </span>
                      {rem.timezone && rem.timezone !== userTimezone && (
                        <span>
                          {t('notifications.reminders.savedAs', {
                            local: rem.remind_at_local,
                            timezone: rem.timezone,
                          })}
                        </span>
                      )}
                      {rem.meeting_id && (
                        <Link
                          to={`/meetings/${rem.meeting_id}`}
                          className="inline-flex items-center gap-1 font-medium text-cyan-300 hover:text-cyan-200"
                        >
                          {t('common.meetingNumber', { id: rem.meeting_id })}
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                      )}
                    </div>

                    {rem.error_message && (
                      <p className="text-xs font-medium text-rose-300">
                        {t('notifications.reminders.errorPrefix', { message: rem.error_message })}
                      </p>
                    )}
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                    {rem.status !== 'completed' && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => onCompleteReminder?.(rem.id)}
                        loading={isBusy}
                        disabled={isBusy}
                      >
                        <Check className="h-3.5 w-3.5 text-emerald-300" />
                        {t('notifications.reminders.complete')}
                      </Button>
                    )}
                    <button
                      type="button"
                      onClick={() => onEditClick?.(rem)}
                      aria-label={t('notifications.reminders.editAria', { title: rem.title })}
                      className="inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/[0.05] px-2.5 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-white/[0.1] hover:text-cyan-200"
                    >
                      <Edit3 className="h-3 w-3" />
                      {t('common.edit')}
                    </button>
                    <button
                      type="button"
                      onClick={() => onDeleteClick?.(rem)}
                      aria-label={t('notifications.reminders.deleteAria', { title: rem.title })}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-400/30 bg-rose-500/10 px-2.5 py-1.5 text-xs font-medium text-rose-300 transition-colors hover:bg-rose-500/20"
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
  )
}
