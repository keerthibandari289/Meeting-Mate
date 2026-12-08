import { Link } from 'react-router-dom'
import {
  AlertCircle,
  CheckCheck,
  Clock,
  ExternalLink,
  MailOpen,
  RefreshCw,
} from 'lucide-react'
import emptyCalendarImg from '../../assets/empty-calendar.svg'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'
import { IllustrationImage } from '../common/IllustrationImage'
import { StatusBadge } from '../common/StatusBadge'
import {
  formatUtcTimestampInTimezone,
  getNotificationTypeMeta,
} from '../../utils/calendarUtils'

const NOTIFICATION_FILTERS = [
  { value: 'all', labelKey: 'notifications.center.filters.all' },
  { value: 'unread', labelKey: 'notifications.center.filters.unread' },
  { value: 'read', labelKey: 'notifications.center.filters.read' },
]

export function NotificationCenterSection({
  notifications = [],
  unreadCount = 0,
  filter = 'all',
  userTimezone = 'UTC',
  loading = false,
  markingAll = false,
  busyNotificationId = null,
  error = '',
  onChangeFilter,
  onRefresh,
  onMarkRead,
  onMarkUnread,
  onMarkAllRead,
}) {
  const { t, uiLanguage } = useTranslation()

  return (
    <Card
      title={t('notifications.center.title')}
      subtitle={t('notifications.center.subtitle', { timezone: userTimezone })}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-white/10 bg-white/[0.04] p-0.5">
            {NOTIFICATION_FILTERS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => onChangeFilter?.(opt.value)}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                  filter === opt.value
                    ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white shadow-sm'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {t(opt.labelKey)}
                {opt.value === 'unread' && unreadCount > 0
                  ? ` (${formatLocalizedNumber(unreadCount, uiLanguage)})`
                  : ''}
              </button>
            ))}
          </div>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onMarkAllRead}
            loading={markingAll}
            disabled={unreadCount === 0 || markingAll}
          >
            <CheckCheck className="h-3.5 w-3.5 text-cyan-300" />
            {t('notifications.center.markAllRead')}
          </Button>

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
      {error && (
        <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3 py-2.5 text-xs text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <span>{error}</span>
        </div>
      )}

      {loading && notifications.length === 0 ? (
        <div className="space-y-3">
          {[1, 2, 3].map((item) => (
            <div key={item} className="mm-shimmer h-20 rounded-xl" />
          ))}
        </div>
      ) : notifications.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-10 text-center">
          <IllustrationImage
            src={emptyCalendarImg}
            alt={t('notifications.center.emptyAll')}
            className="mx-auto h-24 w-auto"
            fallbackClassName="mx-auto h-14 w-14"
          />
          <p className="mt-3 text-sm font-medium text-white">
            {filter === 'unread'
              ? t('notifications.center.emptyUnread')
              : filter === 'read'
                ? t('notifications.center.emptyRead')
                : t('notifications.center.emptyAll')}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('notifications.center.emptyHint')}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {notifications.map((notif) => {
            const typeMeta = getNotificationTypeMeta(notif.notification_type, t)
            const isUnread = !notif.is_read
            const isBusy = busyNotificationId === notif.id

            return (
              <div
                key={notif.id}
                className={`rounded-xl border p-4 transition-all ${
                  isUnread
                    ? 'border-cyan-400/35 bg-gradient-to-r from-indigo-500/15 via-blue-500/10 to-cyan-500/10 shadow-md shadow-indigo-950/30'
                    : 'border-white/[0.07] bg-[#080E23]/65 opacity-85 hover:opacity-100'
                }`}
              >
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {isUnread && (
                        <span
                          className="h-2 w-2 shrink-0 rounded-full bg-rose-400 shadow-[0_0_8px_rgba(251,113,133,0.9)]"
                          aria-label={t('notifications.center.unreadDotAria')}
                        />
                      )}
                      <h4 dir="auto" className="text-sm font-semibold text-white">
                        <FormattedContent content={notif.title} inline size="sm" />
                      </h4>
                      <StatusBadge tone={typeMeta.tone}>{typeMeta.label}</StatusBadge>
                      <StatusBadge tone={isUnread ? 'blue' : 'slate'}>
                        {isUnread
                          ? t('notifications.center.unreadBadge')
                          : t('notifications.center.readBadge')}
                      </StatusBadge>
                      {notif.language_code && (
                        <span className="rounded border border-white/10 bg-white/[0.06] px-1.5 py-0.5 text-[11px] font-medium uppercase text-slate-300">
                          {notif.language_code}
                        </span>
                      )}
                    </div>

                    <div className="text-sm leading-relaxed text-slate-200">
                      <FormattedContent content={notif.message} size="sm" />
                    </div>

                    {notif.original_message && notif.original_message !== notif.message && (
                      <div dir="auto" className="text-xs text-slate-400">
                        <span className="font-medium text-slate-300">
                          {t('notifications.center.originalLabel')}
                        </span>{' '}
                        <FormattedContent content={notif.original_message} inline size="sm" />
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3 text-cyan-300" />
                        {formatUtcTimestampInTimezone(
                          notif.created_at,
                          userTimezone,
                          uiLanguage,
                          t
                        )}
                      </span>
                      {notif.read_at && (
                        <span>
                          {t('notifications.center.readAt', {
                            timestamp: formatUtcTimestampInTimezone(
                              notif.read_at,
                              userTimezone,
                              uiLanguage,
                              t
                            ),
                          })}
                        </span>
                      )}
                      {notif.meeting_id && (
                        <Link
                          to={`/meetings/${notif.meeting_id}`}
                          className="inline-flex items-center gap-1 font-medium text-cyan-300 hover:text-cyan-200"
                        >
                          {t('common.meetingNumber', { id: notif.meeting_id })}
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                      )}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    {isUnread ? (
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => onMarkRead?.(notif.id)}
                        loading={isBusy}
                        disabled={isBusy}
                      >
                        <MailOpen className="h-3.5 w-3.5 text-cyan-300" />
                        {t('notifications.center.markRead')}
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => onMarkUnread?.(notif.id)}
                        loading={isBusy}
                        disabled={isBusy}
                      >
                        {t('notifications.center.markUnread')}
                      </Button>
                    )}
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
