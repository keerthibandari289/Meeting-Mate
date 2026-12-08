import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { Card } from '../common/Card'

const TONE_CLASSES = {
  blue: {
    icon: 'bg-gradient-to-br from-indigo-500/25 to-cyan-500/20 text-cyan-300 border-cyan-400/30',
    accentBar: 'from-indigo-500 to-cyan-400',
  },
  green: {
    icon: 'bg-gradient-to-br from-emerald-500/25 to-teal-500/20 text-emerald-300 border-emerald-400/30',
    accentBar: 'from-emerald-400 to-cyan-400',
  },
  amber: {
    icon: 'bg-gradient-to-br from-amber-500/25 to-orange-500/20 text-amber-300 border-amber-400/30',
    accentBar: 'from-amber-400 to-orange-400',
  },
  red: {
    icon: 'bg-gradient-to-br from-rose-500/25 to-pink-500/20 text-rose-300 border-rose-400/30',
    accentBar: 'from-rose-500 to-pink-400',
  },
}

export function StatCard({
  label,
  value,
  helper,
  icon: Icon,
  tone = 'blue',
  loading = false,
  className = '',
}) {
  const { t, uiLanguage } = useTranslation()
  const displayValue =
    typeof value === 'number' ? formatLocalizedNumber(value, uiLanguage) : value
  const palette = TONE_CLASSES[tone] || TONE_CLASSES.blue

  return (
    <Card
      variant="interactive"
      padding="p-5"
      className={`group flex flex-col justify-between overflow-hidden ${className}`}
    >
      <div
        className={`absolute inset-x-5 top-0 h-[2px] rounded-full bg-gradient-to-r opacity-75 transition-opacity group-hover:opacity-100 ${palette.accentBar}`}
        aria-hidden="true"
      />

      <div className="flex items-start justify-between gap-3 pt-1">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">{label}</p>
          {loading ? (
            <div className="mm-shimmer mt-2.5 h-8 w-16 rounded-lg" />
          ) : (
            <p className="mt-2 font-display text-3xl font-extrabold tracking-tight tabular-nums text-white">
              {displayValue}
            </p>
          )}
        </div>
        {Icon && (
          <div
            className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border transition-transform duration-200 group-hover:scale-105 ${palette.icon}`}
          >
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>
        )}
      </div>

      {helper && (
        <p className="mt-3.5 text-xs text-slate-400">
          {loading ? t('common.loading') : helper}
        </p>
      )}
    </Card>
  )
}
