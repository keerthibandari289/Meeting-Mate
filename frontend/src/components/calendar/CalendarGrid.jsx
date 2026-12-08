import { ChevronLeft, ChevronRight, Link2 } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber, getLocalizedWeekdayLabels } from '../../i18n/formatters'
import { Button } from '../common/Button'
import {
  buildMonthGrid,
  formatMonthYearLabel,
  formatTimeDisplay,
  getEventStatusBadgeMeta,
} from '../../utils/calendarUtils'

export function CalendarGrid({
  year,
  monthIndex,
  selectedDate,
  todayDate,
  eventsByDate = {},
  loading = false,
  onPrevMonth,
  onNextMonth,
  onGoToday,
  onSelectDate,
}) {
  const { t, uiLanguage } = useTranslation()
  const cells = buildMonthGrid(year, monthIndex)
  const monthYearLabel = formatMonthYearLabel(year, monthIndex, uiLanguage)
  const weekdayLabels = getLocalizedWeekdayLabels(uiLanguage, 'short')

  return (
    <div className="mm-glass-card rounded-2xl p-4 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-lg font-semibold text-white">{monthYearLabel}</h3>
          <p className="text-xs text-slate-400">
            {t('calendar.grid.subtitle')}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={onGoToday}
            aria-label={t('calendar.grid.jumpToTodayAria')}
          >
            {t('common.today')}
          </Button>
          <div className="flex items-center rounded-xl border border-white/12 bg-white/[0.04] p-0.5">
            <button
              type="button"
              onClick={onPrevMonth}
              aria-label={t('calendar.grid.prevMonthAria')}
              className="rounded-lg p-1.5 text-slate-300 transition-colors hover:bg-white/10 hover:text-white"
            >
              <ChevronLeft className="h-4 w-4 rtl:rotate-180" />
            </button>
            <button
              type="button"
              onClick={onNextMonth}
              aria-label={t('calendar.grid.nextMonthAria')}
              className="rounded-lg p-1.5 text-slate-300 transition-colors hover:bg-white/10 hover:text-white"
            >
              <ChevronRight className="h-4 w-4 rtl:rotate-180" />
            </button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-7 gap-1.5 text-center text-xs font-semibold uppercase tracking-wider text-slate-400">
        {weekdayLabels.map((day, index) => (
          <div key={`${index}-${day}`} className="py-2">
            {day}
          </div>
        ))}
      </div>

      <div
        className={`grid grid-cols-7 gap-1.5 transition-opacity duration-200 ${
          loading ? 'opacity-60' : 'opacity-100'
        }`}
      >
        {cells.map((cell) => {
          const dayEvents = eventsByDate[cell.dateStr] || []
          const isToday = cell.dateStr === todayDate
          const isSelected = cell.dateStr === selectedDate
          const visiblePreviews = dayEvents.slice(0, 2)
          const overflowCount = Math.max(0, dayEvents.length - visiblePreviews.length)

          return (
            <button
              key={cell.dateStr}
              type="button"
              onClick={() => onSelectDate(cell.dateStr)}
              aria-label={t('calendar.grid.cellAria', {
                date: cell.dateStr,
                count: dayEvents.length,
              })}
              aria-pressed={isSelected}
              className={`group relative flex min-h-[76px] flex-col rounded-xl border p-1.5 text-start transition-all sm:min-h-[96px] sm:p-2 ${
                isSelected
                  ? 'border-cyan-400/70 bg-gradient-to-br from-indigo-500/20 to-cyan-500/15 ring-2 ring-cyan-400/25'
                  : isToday
                    ? 'border-indigo-400/50 bg-indigo-500/12 hover:border-indigo-400/70'
                    : cell.isCurrentMonth
                      ? 'border-white/[0.08] bg-[#080E23]/75 hover:border-white/20 hover:bg-white/[0.06]'
                      : 'border-white/[0.04] bg-[#060918]/50 text-slate-500 hover:border-white/10'
              }`}
            >
              <div className="flex w-full items-center justify-between gap-1">
                <span
                  className={`inline-flex h-6 min-w-6 items-center justify-center rounded-full px-1 font-mono text-xs font-semibold ${
                    isSelected
                      ? 'bg-gradient-to-r from-indigo-500 to-cyan-400 text-white shadow-sm shadow-cyan-500/30'
                      : isToday
                        ? 'bg-indigo-500 text-white'
                        : cell.isCurrentMonth
                          ? 'text-slate-200'
                          : 'text-slate-600'
                  }`}
                >
                  {formatLocalizedNumber(cell.dayNumber, uiLanguage)}
                </span>

                {dayEvents.length > 0 && (
                  <span className="inline-flex items-center gap-0.5">
                    {dayEvents.slice(0, 3).map((evt) => {
                      const meta = getEventStatusBadgeMeta(evt.status, t)
                      return (
                        <span
                          key={evt.id}
                          className={`h-1.5 w-1.5 rounded-full ${meta.dotClass}`}
                        />
                      )
                    })}
                  </span>
                )}
              </div>

              <div className="mt-1.5 hidden w-full space-y-1 sm:block">
                {visiblePreviews.map((evt) => {
                  const meta = getEventStatusBadgeMeta(evt.status, t)
                  return (
                    <div
                      key={evt.id}
                      className={`flex items-center gap-1 truncate rounded-md border px-1.5 py-0.5 text-[11px] font-medium ${meta.pillClass}`}
                      title={`${formatTimeDisplay(evt.start_time, uiLanguage)} • ${evt.title}`}
                    >
                      {evt.meeting_id && (
                        <Link2 className="h-2.5 w-2.5 shrink-0 opacity-80" aria-hidden="true" />
                      )}
                      <span dir="auto" className="truncate">{evt.title}</span>
                    </div>
                  )
                })}
                {overflowCount > 0 && (
                  <p className="px-1 text-[10px] font-medium text-slate-400">
                    {t('calendar.grid.moreEvents', {
                      count: formatLocalizedNumber(overflowCount, uiLanguage),
                    })}
                  </p>
                )}
              </div>
            </button>
          )
        })}
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-white/[0.08] pt-3 text-xs text-slate-400">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-emerald-400" />
          {t('calendar.grid.confirmed')}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-amber-400" />
          {t('calendar.grid.tentative')}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-rose-400" />
          {t('calendar.grid.cancelled')}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Link2 className="h-3.5 w-3.5 text-cyan-300" />
          {t('calendar.grid.linkedToMeeting')}
        </span>
      </div>
    </div>
  )
}
