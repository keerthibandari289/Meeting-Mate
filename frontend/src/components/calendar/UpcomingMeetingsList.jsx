import { Link } from 'react-router-dom'
import { AlertCircle, CalendarClock, Clock, ExternalLink, RefreshCw } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { StatusBadge } from '../common/StatusBadge'
import {
  formatShortDate,
  formatTimeDisplay,
  getEventStatusBadgeMeta,
  sortEventsChronologically,
} from '../../utils/calendarUtils'

export function UpcomingMeetingsList({
  events = [],
  loading = false,
  error = '',
  onRetry,
  onSelectDate,
}) {
  const { t, uiLanguage } = useTranslation()
  const sorted = sortEventsChronologically(events)

  return (
    <Card
      title={t('calendar.upcoming.title')}
      subtitle={t('calendar.upcoming.subtitle')}
      actions={
        onRetry && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onRetry}
            disabled={loading}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {t('common.refresh')}
          </Button>
        )
      }
    >
      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3 py-2.5 text-xs text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <span>{error}</span>
        </div>
      )}

      {loading && sorted.length === 0 ? (
        <div className="space-y-3">
          {[1, 2, 3].map((item) => (
            <div key={item} className="mm-shimmer h-16 rounded-xl" />
          ))}
        </div>
      ) : sorted.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
          <CalendarClock className="mx-auto h-7 w-7 text-cyan-300" />
          <p className="mt-2 text-sm font-medium text-slate-200">
            {t('calendar.upcoming.emptyTitle')}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('calendar.upcoming.emptyBody')}
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {sorted.map((evt) => {
            const statusMeta = getEventStatusBadgeMeta(evt.status, t)
            return (
              <div
                key={evt.id}
                className="flex flex-col justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#080E23]/75 p-3.5 transition-colors hover:border-white/18 sm:flex-row sm:items-center"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onSelectDate?.(evt.event_date)}
                      dir="auto"
                      className="truncate text-start text-sm font-semibold text-white transition-colors hover:text-cyan-300"
                    >
                      {evt.title}
                    </button>
                    <StatusBadge tone={statusMeta.tone} dot>
                      {statusMeta.label}
                    </StatusBadge>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                    <span>{formatShortDate(evt.event_date, uiLanguage, t)}</span>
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

                <div className="flex shrink-0 items-center gap-2">
                  {evt.meeting_id && (
                    <Link
                      to={`/meetings/${evt.meeting_id}`}
                      className="inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/[0.06] px-2.5 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-cyan-400/40 hover:text-cyan-200"
                    >
                      {t('calendar.upcoming.viewMeeting')}
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </Card>
  )
}
