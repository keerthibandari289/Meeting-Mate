import { ArrowRight, Calendar, Globe, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useTranslation } from '../../hooks/useTranslation'
import {
  formatMeetingDate,
  getMeetingStatusMeta,
  getSummaryPreview,
  resolveLanguageName,
} from '../../utils/meetingUtils'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'
import { StatusBadge } from '../common/StatusBadge'

const TOP_ACCENT_TONES = {
  green: 'from-emerald-400/75 to-cyan-400/75',
  blue: 'from-cyan-400/75 to-indigo-500/75',
  red: 'from-rose-500/75 to-pink-500/75',
  slate: 'from-slate-500/50 to-slate-400/50',
}

export function MeetingCard({
  meeting,
  detail,
  detailLoading = false,
  languages = [],
  onDeleteRequest,
  detailsTo,
  detailsState,
}) {
  const { t, uiLanguage } = useTranslation()
  const statusMeta = getMeetingStatusMeta(meeting.status, t)
  const summaryText =
    meeting.summary_preview ??
    (detail?.summary?.original_summary || detail?.summary?.translated_summary || '')
  const summaryPreview = getSummaryPreview(summaryText, 150)
  const languageCode =
    meeting.language_code ??
    (detail?.transcript?.language_code || detail?.summary?.language_code || null)
  const languageLabel = resolveLanguageName(languageCode, languages)
  const accentGrad = TOP_ACCENT_TONES[statusMeta.tone] || TOP_ACCENT_TONES.blue

  return (
    <Card
      variant="interactive"
      padding="p-5"
      className="group flex flex-col justify-between gap-4 overflow-hidden hover:-translate-y-0.5"
    >
      <div
        className={`absolute inset-x-5 top-0 h-[2px] rounded-full bg-gradient-to-r opacity-70 transition-opacity group-hover:opacity-100 ${accentGrad}`}
        aria-hidden="true"
      />

      <div className="space-y-3 pt-1">
        <div className="flex items-start justify-between gap-2.5">
          <Link
            to={detailsTo || `/meetings/${meeting.id}`}
            state={detailsState}
            className="line-clamp-2 font-display text-base font-semibold text-white transition-colors group-hover:text-cyan-200"
          >
            {meeting.title}
          </Link>
          <StatusBadge tone={statusMeta.tone} dot className="shrink-0">
            {statusMeta.label}
          </StatusBadge>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.06] bg-white/[0.04] px-2 py-1">
            <Calendar className="h-3.5 w-3.5 text-indigo-300" aria-hidden="true" />
            {formatMeetingDate(meeting.meeting_date, uiLanguage, t)}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.06] bg-white/[0.04] px-2 py-1">
            <Globe className="h-3.5 w-3.5 text-cyan-300" aria-hidden="true" />
            {detailLoading
              ? t('meetings.card.checkingLanguage')
              : languageLabel || t('meetings.card.languageUnavailable')}
          </span>
        </div>

        <div className="rounded-xl border border-white/[0.07] bg-[#070B1E]/75 p-3">
          {detailLoading ? (
            <div className="space-y-1.5">
              <div className="mm-shimmer h-3 w-full rounded" />
              <div className="mm-shimmer h-3 w-4/5 rounded" />
            </div>
          ) : summaryPreview ? (
            <p dir="auto" className="line-clamp-3 text-xs leading-relaxed text-slate-300">
              <FormattedContent content={summaryPreview} inline size="sm" />
            </p>
          ) : (
            <p className="text-xs italic text-slate-500">
              {meeting.status === 'processing'
                ? t('meetings.card.noSummaryProcessing')
                : meeting.status === 'failed'
                  ? t('meetings.card.noSummaryFailed')
                  : t('meetings.card.noSummaryDefault')}
            </p>
          )}
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-white/[0.08] pt-3">
        <Link
          to={detailsTo || `/meetings/${meeting.id}`}
          state={detailsState}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-cyan-300 transition-colors hover:text-cyan-200"
        >
          <span>{t('meetings.card.openDetails')}</span>
          <ArrowRight
            className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5 rtl:rotate-180"
            aria-hidden="true"
          />
        </Link>

        <Button
          variant="ghost"
          size="sm"
          onClick={() => onDeleteRequest?.(meeting)}
          aria-label={t('meetings.card.deleteAria', { title: meeting.title })}
          className="text-slate-400 hover:bg-rose-500/15 hover:text-rose-300"
        >
          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{t('common.delete')}</span>
        </Button>
      </div>
    </Card>
  )
}
