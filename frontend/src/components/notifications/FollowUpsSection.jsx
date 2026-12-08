import { Link } from 'react-router-dom'
import { AlertCircle, AlarmPlus, Calendar, ExternalLink, ListChecks, RefreshCw } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'
import { formatShortDate } from '../../utils/calendarUtils'

export function FollowUpsSection({
  followUps = [],
  loading = false,
  error = '',
  onRefresh,
  onCreateReminderForFollowUp,
}) {
  const { t, uiLanguage } = useTranslation()

  return (
    <Card
      title={t('notifications.followUps.title')}
      subtitle={t('notifications.followUps.subtitle')}
      actions={
        onRefresh && (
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
        )
      }
    >
      {error && (
        <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3 py-2.5 text-xs text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <span>{error}</span>
        </div>
      )}

      {loading && followUps.length === 0 ? (
        <div className="space-y-3">
          {[1, 2].map((item) => (
            <div key={item} className="mm-shimmer h-20 rounded-xl" />
          ))}
        </div>
      ) : followUps.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
          <ListChecks className="mx-auto h-7 w-7 text-cyan-300" />
          <p className="mt-2 text-sm font-medium text-slate-200">
            {t('notifications.followUps.emptyTitle')}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('notifications.followUps.emptyBody')}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {followUps.map((fu) => (
            <div
              key={`${fu.meeting_id}-${fu.id}`}
              className="flex flex-col justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-3.5 transition-colors hover:border-white/18 sm:flex-row sm:items-center"
            >
              <div className="min-w-0 space-y-1">
                <div className="text-sm font-medium text-white">
                  <FormattedContent content={fu.description} size="sm" />
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="h-3 w-3 text-cyan-300" />
                    {t('notifications.followUps.followUpDate')}{' '}
                    <strong className="font-medium text-slate-200">
                      {fu.follow_up_date
                        ? formatShortDate(fu.follow_up_date, uiLanguage, t)
                        : t('common.notSpecified')}
                    </strong>
                  </span>
                  <Link
                    to={`/meetings/${fu.meeting_id}`}
                    className="inline-flex items-center gap-1 font-medium text-cyan-300 hover:text-cyan-200"
                  >
                    {fu.meeting_title || t('common.meetingNumber', { id: fu.meeting_id })}
                    <ExternalLink className="h-3 w-3" />
                  </Link>
                </div>
              </div>

              <div className="shrink-0">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => onCreateReminderForFollowUp?.(fu)}
                >
                  <AlarmPlus className="h-3.5 w-3.5 text-cyan-300" />
                  {t('notifications.followUps.setReminder')}
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  )
}
