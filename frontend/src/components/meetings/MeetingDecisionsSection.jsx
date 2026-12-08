import { Calendar, Gavel } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { formatMeetingDate } from '../../utils/meetingUtils'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'

export function MeetingDecisionsSection({
  decisions = [],
  meetingTitle = '',
  meetingDate = '',
  loading = false,
}) {
  const { t, uiLanguage } = useTranslation()

  return (
    <Card>
      <div className="mb-4 flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-violet-400/30 bg-violet-500/15 text-violet-300">
          <Gavel className="h-4 w-4" aria-hidden="true" />
        </div>
        <div>
          <h3 className="font-display text-base font-semibold text-white">
            {t('meetingDetails.decisionsTitle')}
          </h3>
          <p className="text-xs text-slate-400">
            {t('meetingDetails.decisionsSubtitle', {
              count: formatLocalizedNumber(decisions.length, uiLanguage),
            })}
          </p>
        </div>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[1, 2].map((idx) => (
            <div key={idx} className="mm-shimmer h-16 rounded-xl" />
          ))}
        </div>
      ) : decisions.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
          <p className="text-sm font-medium text-slate-200">
            {t('meetingDetails.noDecisionsTitle')}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('meetingDetails.noDecisionsBody')}
          </p>
        </div>
      ) : (
        <ul className="space-y-3">
          {decisions.map((item, idx) => (
            <li
              key={item.id || idx}
              className="rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4 transition-colors hover:border-violet-400/30"
            >
              <div className="text-sm font-medium text-white">
                <FormattedContent content={item.decision} size="sm" />
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-400">
                {meetingTitle && (
                  <Link
                    to={`/meetings/${item.meeting_id}`}
                    className="font-medium text-cyan-300 hover:underline"
                  >
                    {meetingTitle}
                  </Link>
                )}
                {meetingDate && (
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="h-3.5 w-3.5 text-violet-300" aria-hidden="true" />
                    {formatMeetingDate(meetingDate, uiLanguage, t)}
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
