import { useState } from 'react'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { formatDurationSeconds } from '../../utils/meetingUtils'

function getNiceMax(values, minFloor = 1) {
  const max = Math.max(0, ...values)
  if (max <= 0) return minFloor
  return max
}

export function DurationTrendChart({
  data = [],
  uiLanguage = 'en',
  t,
}) {
  const [activeIndex, setActiveIndex] = useState(null)

  if (!Array.isArray(data) || data.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center rounded-xl border border-dashed border-white/15 bg-white/[0.02] px-4 text-center text-xs text-slate-400">
        {t('analytics.duration.noDurationData')}
      </div>
    )
  }

  const width = 680
  const height = 240
  const padL = 56
  const padR = 20
  const padT = 20
  const padB = 42
  const innerW = width - padL - padR
  const innerH = height - padT - padB

  const maxSec = getNiceMax(
    data.map((d) => Math.max(Number(d.total_duration_seconds) || 0, Number(d.average_duration_seconds) || 0)),
    60
  )

  const points = data.map((d, idx) => {
    const x =
      data.length === 1
        ? padL + innerW / 2
        : padL + (idx / (data.length - 1)) * innerW
    const totalVal = Number(d.total_duration_seconds) || 0
    const avgVal = Number(d.average_duration_seconds) || 0
    const yTotal = padT + innerH - (totalVal / maxSec) * innerH
    const yAvg = padT + innerH - (avgVal / maxSec) * innerH
    return { ...d, x, yTotal, yAvg, totalVal, avgVal }
  })

  const totalLinePath = points.map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.yTotal.toFixed(1)}`).join(' ')
  const avgLinePath = points.map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.yAvg.toFixed(1)}`).join(' ')
  const areaPath =
    points.length > 1
      ? `${totalLinePath} L ${points[points.length - 1].x.toFixed(1)} ${(padT + innerH).toFixed(1)} L ${points[0].x.toFixed(1)} ${(padT + innerH).toFixed(1)} Z`
      : ''

  const gridTicks = [0, 0.25, 0.5, 0.75, 1]
  const activePoint = activeIndex !== null ? points[activeIndex] : null
  const labelStep = Math.max(1, Math.ceil(points.length / 6))

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-4">
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-full bg-cyan-400" />
            {t('analytics.duration.chartTotal')}
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-full bg-indigo-400" />
            {t('analytics.duration.chartAvg')}
          </span>
        </div>

        {activePoint && (
          <div className="rounded-lg border border-cyan-400/30 bg-[#0B1228]/95 px-2.5 py-1 text-[11px] text-slate-200 shadow-lg">
            <span className="font-semibold text-white">{activePoint.date}</span>
            {' • '}
            <span className="text-cyan-300">
              {t('analytics.duration.chartTotal')}:{' '}
              {formatDurationSeconds(activePoint.totalVal, t, uiLanguage)}
            </span>
            {' • '}
            <span className="text-indigo-300">
              {t('analytics.duration.chartAvg')}:{' '}
              {formatDurationSeconds(activePoint.avgVal, t, uiLanguage)}
            </span>
            {' • '}
            <span className="text-slate-400">
              {t('analytics.duration.chartMeetingsCount', {
                count: formatLocalizedNumber(activePoint.meeting_count, uiLanguage),
              })}
            </span>
          </div>
        )}
      </div>

      <div className="relative w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-60 w-full min-w-[340px]"
          role="img"
          aria-label={t('analytics.duration.title')}
        >
          <defs>
            <linearGradient id="mmDurationAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.32" />
              <stop offset="100%" stopColor="#6366F1" stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {gridTicks.map((ratio) => {
            const y = padT + innerH - ratio * innerH
            const valSec = ratio * maxSec
            const mins = Math.round(valSec / 60)
            return (
              <g key={ratio}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke="rgba(148, 163, 184, 0.14)"
                  strokeDasharray="4 4"
                />
                <text
                  x={padL - 8}
                  y={y + 4}
                  textAnchor="end"
                  className="fill-slate-400 text-[10px]"
                >
                  {formatLocalizedNumber(mins, uiLanguage)}m
                </text>
              </g>
            )
          })}

          {areaPath && <path d={areaPath} fill="url(#mmDurationAreaGrad)" />}
          {points.length > 1 && (
            <>
              <path
                d={totalLinePath}
                fill="none"
                stroke="#22D3EE"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d={avgLinePath}
                fill="none"
                stroke="#818CF8"
                strokeWidth="2"
                strokeDasharray="5 4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </>
          )}

          {points.map((pt, idx) => {
            const showLabel = idx % labelStep === 0 || idx === points.length - 1
            const isHovered = activeIndex === idx
            return (
              <g
                key={pt.date}
                onMouseEnter={() => setActiveIndex(idx)}
                onMouseLeave={() => setActiveIndex(null)}
                onFocus={() => setActiveIndex(idx)}
                onBlur={() => setActiveIndex(null)}
                tabIndex={0}
                className="cursor-pointer focus:outline-none"
              >
                <circle
                  cx={pt.x}
                  cy={pt.yTotal}
                  r={isHovered ? 6 : 4.5}
                  fill="#060918"
                  stroke="#22D3EE"
                  strokeWidth="2.5"
                />
                <circle
                  cx={pt.x}
                  cy={pt.yAvg}
                  r={isHovered ? 5 : 3.5}
                  fill="#060918"
                  stroke="#818CF8"
                  strokeWidth="2"
                />
                {showLabel && (
                  <text
                    x={pt.x}
                    y={height - 12}
                    textAnchor="middle"
                    className="fill-slate-400 text-[10px]"
                  >
                    {pt.date.slice(5)}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
      </div>
    </div>
  )
}

export function ActionStatusDonutChart({
  actionItems = {},
  uiLanguage = 'en',
  t,
}) {
  const [hoveredKey, setHoveredKey] = useState(null)
  const total = Number(actionItems.total) || 0

  if (total === 0) {
    return (
      <div className="flex h-52 items-center justify-center rounded-xl border border-dashed border-white/15 bg-white/[0.02] px-4 text-center text-xs text-slate-400">
        {t('analytics.actions.noActionItems')}
      </div>
    )
  }

  const slices = [
    {
      key: 'completed',
      label: t('analytics.actions.completed'),
      count: Number(actionItems.completed) || 0,
      color: '#10B981',
      textClass: 'text-emerald-300',
      dotClass: 'bg-emerald-400',
    },
    {
      key: 'in_progress',
      label: t('analytics.actions.inProgress'),
      count: Number(actionItems.in_progress) || 0,
      color: '#F59E0B',
      textClass: 'text-amber-300',
      dotClass: 'bg-amber-400',
    },
    {
      key: 'pending',
      label: t('analytics.actions.pending'),
      count: Number(actionItems.pending) || 0,
      color: '#6366F1',
      textClass: 'text-indigo-300',
      dotClass: 'bg-indigo-400',
    },
  ]

  const radius = 58
  const circumference = 2 * Math.PI * radius
  let cumulativeOffset = 0

  const renderedSlices = slices.map((slice) => {
    const ratio = total > 0 ? slice.count / total : 0
    const dashLen = ratio * circumference
    const dashOffset = -cumulativeOffset
    cumulativeOffset += dashLen
    return {
      ...slice,
      pct: Math.round(ratio * 1000) / 10,
      dashLen,
      dashOffset,
    }
  })

  const hoveredSlice = renderedSlices.find((s) => s.key === hoveredKey)
  const centerPct = hoveredSlice
    ? hoveredSlice.pct
    : Number(actionItems.completion_percentage) || 0
  const centerLabel = hoveredSlice
    ? hoveredSlice.label
    : t('analytics.actions.completed')

  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:justify-around">
      <div className="relative flex h-44 w-44 shrink-0 items-center justify-center">
        <svg viewBox="0 0 160 160" className="h-44 w-44 -rotate-90" role="img" aria-label={t('analytics.actions.donutTitle')}>
          <circle
            cx="80"
            cy="80"
            r={radius}
            fill="none"
            stroke="rgba(255,255,255,0.08)"
            strokeWidth="16"
          />
          {renderedSlices.map((slice) =>
            slice.count > 0 ? (
              <circle
                key={slice.key}
                cx="80"
                cy="80"
                r={radius}
                fill="none"
                stroke={slice.color}
                strokeWidth={hoveredKey === slice.key ? '20' : '16'}
                strokeDasharray={`${slice.dashLen} ${circumference}`}
                strokeDashoffset={slice.dashOffset}
                className="cursor-pointer transition-all duration-200"
                onMouseEnter={() => setHoveredKey(slice.key)}
                onMouseLeave={() => setHoveredKey(null)}
              />
            ) : null
          )}
        </svg>

        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="font-display text-2xl font-bold tabular-nums text-white">
            {formatLocalizedNumber(centerPct, uiLanguage)}%
          </span>
          <span className="max-w-[92px] truncate text-[11px] font-medium text-slate-400">
            {centerLabel}
          </span>
        </div>
      </div>

      <div className="w-full max-w-xs space-y-2.5">
        {renderedSlices.map((slice) => (
          <div
            key={slice.key}
            onMouseEnter={() => setHoveredKey(slice.key)}
            onMouseLeave={() => setHoveredKey(null)}
            className="flex items-center justify-between rounded-xl border border-white/[0.07] bg-[#080E23]/75 px-3 py-2 text-xs transition-colors hover:border-cyan-400/35"
          >
            <span className="flex items-center gap-2 text-slate-200">
              <span className={`h-2.5 w-2.5 rounded-full ${slice.dotClass}`} />
              <span>{slice.label}</span>
            </span>
            <span className={`font-semibold tabular-nums ${slice.textClass}`}>
              {formatLocalizedNumber(slice.count, uiLanguage)} (
              {formatLocalizedNumber(slice.pct, uiLanguage)}%)
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function CompletedVsPendingBarChart({
  actionItems = {},
  uiLanguage = 'en',
  t,
}) {
  const total = Number(actionItems.total) || 0

  if (total === 0) {
    return (
      <div className="flex h-52 items-center justify-center rounded-xl border border-dashed border-white/15 bg-white/[0.02] px-4 text-center text-xs text-slate-400">
        {t('analytics.actions.noActionItems')}
      </div>
    )
  }

  const bars = [
    {
      key: 'completed',
      label: t('analytics.actions.completed'),
      value: Number(actionItems.completed) || 0,
      barClass: 'from-emerald-500 to-cyan-400',
      textClass: 'text-emerald-300',
    },
    {
      key: 'inProgress',
      label: t('analytics.actions.inProgress'),
      value: Number(actionItems.in_progress) || 0,
      barClass: 'from-amber-500 to-yellow-400',
      textClass: 'text-amber-300',
    },
    {
      key: 'pending',
      label: t('analytics.actions.pending'),
      value: Number(actionItems.pending) || 0,
      barClass: 'from-indigo-500 to-blue-400',
      textClass: 'text-indigo-300',
    },
    {
      key: 'overdue',
      label: t('analytics.actions.overdue'),
      value: Number(actionItems.overdue) || 0,
      barClass: 'from-rose-500 to-pink-400',
      textClass: 'text-rose-300',
    },
  ]

  const maxVal = Math.max(1, ...bars.map((b) => b.value))

  return (
    <div className="space-y-3.5">
      {bars.map((bar) => {
        const widthPct = Math.round((bar.value / maxVal) * 100)
        const sharePct = Math.round((bar.value / total) * 1000) / 10
        return (
          <div key={bar.key} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-200">{bar.label}</span>
              <span className={`font-semibold tabular-nums ${bar.textClass}`}>
                {formatLocalizedNumber(bar.value, uiLanguage)} (
                {formatLocalizedNumber(sharePct, uiLanguage)}%)
              </span>
            </div>
            <div className="h-3 w-full overflow-hidden rounded-full bg-white/[0.06]">
              <div
                className={`h-full rounded-full bg-gradient-to-r ${bar.barClass} transition-all duration-500`}
                style={{ width: `${bar.value > 0 ? Math.max(4, widthPct) : 0}%` }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function MeetingTrendsChart({
  data = [],
  uiLanguage = 'en',
  t,
}) {
  const [hoveredIdx, setHoveredIdx] = useState(null)

  if (!Array.isArray(data) || data.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center rounded-xl border border-dashed border-white/15 bg-white/[0.02] px-4 text-center text-xs text-slate-400">
        {t('analytics.trends.noTrends')}
      </div>
    )
  }

  const width = 680
  const height = 240
  const padL = 42
  const padR = 18
  const padT = 18
  const padB = 42
  const innerW = width - padL - padR
  const innerH = height - padT - padB

  const maxCount = Math.max(1, ...data.map((d) => Number(d.count) || 0))
  const slotWidth = innerW / data.length
  const barWidth = Math.min(22, Math.max(6, slotWidth * 0.34))
  const labelStep = Math.max(1, Math.ceil(data.length / 7))

  const activeItem = hoveredIdx !== null ? data[hoveredIdx] : null

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-sm bg-emerald-400" />
            {t('analytics.trends.completedSeries')}
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-sm bg-rose-400" />
            {t('analytics.trends.failedSeries')}
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-full bg-cyan-400" />
            {t('analytics.trends.totalSeries')}
          </span>
        </div>

        {activeItem && (
          <div className="rounded-lg border border-indigo-400/35 bg-[#0B1228]/95 px-2.5 py-1 text-[11px] text-slate-200 shadow-lg">
            <span className="font-semibold text-white">{activeItem.period}</span>
            {' • '}
            <span className="text-cyan-300">
              {t('analytics.trends.totalSeries')}:{' '}
              {formatLocalizedNumber(activeItem.count, uiLanguage)}
            </span>
            {' • '}
            <span className="text-emerald-300">
              {t('analytics.trends.completedSeries')}:{' '}
              {formatLocalizedNumber(activeItem.completed, uiLanguage)}
            </span>
            {' • '}
            <span className="text-rose-300">
              {t('analytics.trends.failedSeries')}:{' '}
              {formatLocalizedNumber(activeItem.failed, uiLanguage)}
            </span>
          </div>
        )}
      </div>

      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-60 w-full min-w-[340px]"
          role="img"
          aria-label={t('analytics.trends.title')}
        >
          {[0, 0.5, 1].map((ratio) => {
            const y = padT + innerH - ratio * innerH
            const val = Math.round(ratio * maxCount)
            return (
              <g key={ratio}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke="rgba(148, 163, 184, 0.14)"
                  strokeDasharray="4 4"
                />
                <text
                  x={padL - 8}
                  y={y + 4}
                  textAnchor="end"
                  className="fill-slate-400 text-[10px]"
                >
                  {formatLocalizedNumber(val, uiLanguage)}
                </text>
              </g>
            )
          })}

          {data.map((item, idx) => {
            const centerX = padL + slotWidth * idx + slotWidth / 2
            const compH = ((Number(item.completed) || 0) / maxCount) * innerH
            const failH = ((Number(item.failed) || 0) / maxCount) * innerH
            const yTotal = padT + innerH - ((Number(item.count) || 0) / maxCount) * innerH
            const showLabel = idx % labelStep === 0 || idx === data.length - 1

            return (
              <g
                key={item.period}
                onMouseEnter={() => setHoveredIdx(idx)}
                onMouseLeave={() => setHoveredIdx(null)}
                onFocus={() => setHoveredIdx(idx)}
                onBlur={() => setHoveredIdx(null)}
                tabIndex={0}
                className="cursor-pointer focus:outline-none"
              >
                <rect
                  x={centerX - barWidth - 1.5}
                  y={padT + innerH - compH}
                  width={barWidth}
                  height={Math.max(0, compH)}
                  rx="3"
                  fill="#10B981"
                  opacity={hoveredIdx === idx ? 1 : 0.85}
                />
                <rect
                  x={centerX + 1.5}
                  y={padT + innerH - failH}
                  width={barWidth}
                  height={Math.max(0, failH)}
                  rx="3"
                  fill="#F43F5E"
                  opacity={hoveredIdx === idx ? 1 : 0.85}
                />
                <circle
                  cx={centerX}
                  cy={yTotal}
                  r={hoveredIdx === idx ? 4.5 : 3.5}
                  fill="#060918"
                  stroke="#22D3EE"
                  strokeWidth="2"
                />
                {showLabel && (
                  <text
                    x={centerX}
                    y={height - 12}
                    textAnchor="middle"
                    className="fill-slate-400 text-[10px]"
                  >
                    {item.period.length > 7 ? item.period.slice(5) : item.period}
                  </text>
                )}
              </g>
            )
          })}
        </svg>
      </div>
    </div>
  )
}
