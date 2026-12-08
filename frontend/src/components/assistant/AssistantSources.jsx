import { Link } from 'react-router-dom'
import { Calendar, ExternalLink, FileText } from 'lucide-react'
import { useLanguage } from '../../context/LanguageContext'
import { formatLocalizedDateTime } from '../../i18n/formatters'
import { FormattedContent } from '../common/FormattedContent'

const SOURCE_TYPE_KEYS = {
  summary: 'assistant.sources.types.summary',
  transcript: 'assistant.sources.types.transcript',
  decision: 'assistant.sources.types.decision',
  action_item: 'assistant.sources.types.action_item',
  follow_up: 'assistant.sources.types.follow_up',
  translation: 'assistant.sources.types.translation',
  suggestion: 'assistant.sources.types.suggestion',
}

export function AssistantSources({ sources = [], onSourceClick }) {
  const { t, uiLanguage } = useLanguage()

  if (!Array.isArray(sources) || sources.length === 0) {
    return null
  }

  return (
    <div className="mt-3 space-y-2 border-t border-white/[0.08] pt-2.5">
      <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-cyan-300/90">
        <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{t('assistant.sources.heading')}</span>
      </div>

      <ul className="space-y-2">
        {sources.map((src, idx) => {
          const typeKey = SOURCE_TYPE_KEYS[src.source_type] || 'assistant.sources.types.summary'
          const formattedDate = src.meeting_date
            ? formatLocalizedDateTime(src.meeting_date, uiLanguage, {
                year: 'numeric',
                month: 'short',
                day: 'numeric',
              })
            : t('common.dateUnavailable')

          return (
            <li
              key={`${src.meeting_id}-${src.source_type}-${idx}`}
              className="rounded-xl border border-white/[0.08] bg-[#070C1D]/90 p-2.5 text-xs transition-colors hover:border-cyan-400/35"
            >
              <div className="flex items-start justify-between gap-2">
                <Link
                  to={`/meetings/${src.meeting_id}`}
                  onClick={() => onSourceClick?.(src)}
                  className="inline-flex items-center gap-1 font-semibold text-cyan-300 transition-colors hover:text-cyan-200 hover:underline"
                >
                  <span>{src.meeting_title || t('common.meetingNumber', { id: src.meeting_id })}</span>
                  <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                </Link>

                <span className="shrink-0 rounded-md border border-indigo-400/30 bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-medium text-indigo-200">
                  {t(typeKey)}
                </span>
              </div>

              <div className="mt-1 flex items-center gap-1 text-[11px] text-slate-400">
                <Calendar className="h-3 w-3 shrink-0 text-slate-500" aria-hidden="true" />
                <span>{formattedDate}</span>
              </div>

              {src.excerpt && (
                <p
                  dir="auto"
                  className="mt-1.5 line-clamp-2 text-[11px] leading-relaxed text-slate-300/90"
                >
                  “<FormattedContent content={src.excerpt} inline size="sm" />”
                </p>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
