import { CheckSquare, FileAudio } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useTranslation } from '../../hooks/useTranslation'
import { formatMeetingDate, getActionStatusMeta, getMeetingStatusMeta } from '../../utils/meetingUtils'
import { stripMarkdownToPlainText } from '../../utils/markdownParser'
import { StatusBadge } from '../common/StatusBadge'

export function RecentActivityList({ meetings = [], actionItems = [], loading = false }) {
  const { t, uiLanguage } = useTranslation()

  if (loading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3].map((idx) => (
          <div
            key={idx}
            className="mm-shimmer h-14 rounded-xl border border-white/[0.06]"
          />
        ))}
      </div>
    )
  }

  const meetingEvents = meetings.slice(0, 4).map((meeting) => {
    const meta = getMeetingStatusMeta(meeting.status, t)
    return {
      key: `meeting-${meeting.id}`,
      to: `/meetings/${meeting.id}`,
      icon: FileAudio,
      title: meeting.title,
      subtitle: t('dashboard.activityMeetingSubtitle', {
        date: formatMeetingDate(meeting.created_at || meeting.meeting_date, uiLanguage, t),
      }),
      badgeLabel: meta.label,
      badgeTone: meta.tone,
      iconTone: 'bg-indigo-500/20 text-indigo-300 border-indigo-400/30',
    }
  })

  const taskEvents = actionItems.slice(0, 4).map((item) => {
    const meta = getActionStatusMeta(item.status, t)
    return {
      key: `action-${item.id}`,
      to: `/meetings/${item.meeting_id}`,
      icon: CheckSquare,
      title: stripMarkdownToPlainText(item.task),
      subtitle: item.meeting_title
        ? t('dashboard.activityActionFrom', { title: item.meeting_title })
        : t('dashboard.activityActionMeeting', { id: item.meeting_id }),
      badgeLabel: meta.label,
      badgeTone: meta.tone,
      iconTone: 'bg-cyan-500/20 text-cyan-300 border-cyan-400/30',
    }
  })

  const activities = [...meetingEvents, ...taskEvents].slice(0, 6)

  if (activities.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
        <p className="text-sm font-semibold text-slate-200">{t('dashboard.noActivityTitle')}</p>
        <p className="mt-1 text-xs text-slate-400">{t('dashboard.noActivityBody')}</p>
      </div>
    )
  }

  return (
    <div className="space-y-1.5">
      {activities.map(({ key, to, icon: Icon, title, subtitle, badgeLabel, badgeTone, iconTone }) => (
        <Link
          key={key}
          to={to}
          className="group flex items-center justify-between gap-3 rounded-xl border border-transparent px-2.5 py-2.5 transition-all hover:border-white/10 hover:bg-white/[0.05]"
        >
          <div className="flex min-w-0 items-center gap-3">
            <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border ${iconTone}`}>
              <Icon className="h-4 w-4" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p dir="auto" className="truncate text-sm font-medium text-slate-100 transition-colors group-hover:text-cyan-200">
                {title}
              </p>
              <p dir="auto" className="truncate text-xs text-slate-400">{subtitle}</p>
            </div>
          </div>
          <StatusBadge tone={badgeTone} className="shrink-0">
            {badgeLabel}
          </StatusBadge>
        </Link>
      ))}
    </div>
  )
}
