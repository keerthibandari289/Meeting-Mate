import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useTranslation } from '../../hooks/useTranslation'
import { Card } from './Card'
import { StatusBadge } from './StatusBadge'

export function ModulePlaceholder({
  icon: Icon,
  badgeText,
  title,
  description,
  endpoints = [],
  actionLabel,
  actionTo = '/dashboard',
}) {
  const { t } = useTranslation()

  return (
    <Card className="flex flex-col gap-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
            <Icon className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <StatusBadge tone="blue">{badgeText || t('placeholders.defaultBadge')}</StatusBadge>
            <h2 className="mt-2 font-display text-xl font-bold text-white">{title}</h2>
            <p className="mt-1 max-w-2xl text-sm leading-relaxed text-slate-300">
              {description}
            </p>
          </div>
        </div>
      </div>

      {endpoints.length > 0 && (
        <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/75 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            {t('placeholders.endpointsHeading')}
          </p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {endpoints.map((ep) => (
              <code
                key={ep}
                className="rounded-lg border border-white/10 bg-white/[0.05] px-2.5 py-1 text-xs font-medium text-cyan-200"
              >
                {ep}
              </code>
            ))}
          </div>
        </div>
      )}

      <div>
        <Link
          to={actionTo}
          className="inline-flex items-center gap-2 text-sm font-semibold text-cyan-300 transition-colors hover:text-cyan-200"
        >
          <span>{actionLabel || t('placeholders.defaultAction')}</span>
          <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
        </Link>
      </div>
    </Card>
  )
}
