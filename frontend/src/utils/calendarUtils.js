import { translateRuntime } from '../i18n'
import { getIntlLocaleTag } from '../i18n/formatters'

const FALLBACK_TIMEZONES = [
  'UTC',
  'Asia/Kolkata',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'America/Toronto',
  'America/Sao_Paulo',
  'Europe/London',
  'Europe/Paris',
  'Europe/Berlin',
  'Europe/Madrid',
  'Asia/Dubai',
  'Asia/Singapore',
  'Asia/Tokyo',
  'Asia/Shanghai',
  'Australia/Sydney',
  'Pacific/Auckland',
]

export function pad2(value) {
  return String(value).padStart(2, '0')
}

export function toIsoDateString(year, monthIndex, day) {
  const utcDate = new Date(Date.UTC(year, monthIndex, day))
  return `${utcDate.getUTCFullYear()}-${pad2(utcDate.getUTCMonth() + 1)}-${pad2(utcDate.getUTCDate())}`
}

export function parseIsoDateParts(isoDate) {
  if (typeof isoDate !== 'string') return null
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim())
  if (!match) return null

  const year = Number(match[1])
  const monthIndex = Number(match[2]) - 1
  const day = Number(match[3])
  const check = new Date(Date.UTC(year, monthIndex, day))
  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== monthIndex ||
    check.getUTCDate() !== day
  ) {
    return null
  }
  return { year, monthIndex, day }
}

export function getTodayInTimezone(timeZone = 'UTC') {
  const tryZone = (tz) => {
    const formatter = new Intl.DateTimeFormat('en-CA', {
      timeZone: tz,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    })
    return formatter.format(new Date())
  }

  try {
    const formatted = tryZone(timeZone || 'UTC')
    if (parseIsoDateParts(formatted)) {
      return formatted
    }
  } catch {
    // Fallback to UTC below if IANA timezone string is unsupported by browser Intl
  }

  try {
    return tryZone('UTC')
  } catch {
    const now = new Date()
    return toIsoDateString(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())
  }
}

export function getMonthRange(year, monthIndex, locale) {
  const daysInMonth = new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate()
  return {
    startDate: toIsoDateString(year, monthIndex, 1),
    endDate: toIsoDateString(year, monthIndex, daysInMonth),
    daysInMonth,
    monthLabel: formatMonthYearLabel(year, monthIndex, locale),
  }
}

export function formatMonthYearLabel(year, monthIndex, locale) {
  return new Intl.DateTimeFormat(getIntlLocaleTag(locale, { gregorian: true }), {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(year, monthIndex, 1)))
}

export function formatSelectedDateHeading(isoDate, locale, t = translateRuntime) {
  const parts = parseIsoDateParts(isoDate)
  if (!parts) return isoDate || t('calendar.selectDateFallback')
  return new Intl.DateTimeFormat(getIntlLocaleTag(locale, { gregorian: true }), {
    weekday: 'long',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(parts.year, parts.monthIndex, parts.day)))
}

export function formatShortDate(isoDate, locale, t = translateRuntime) {
  const parts = parseIsoDateParts(isoDate)
  if (!parts) return isoDate || t('common.notAvailable')
  return new Intl.DateTimeFormat(getIntlLocaleTag(locale, { gregorian: true }), {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(parts.year, parts.monthIndex, parts.day)))
}

export function buildMonthGrid(year, monthIndex) {
  const firstDayOfWeek = new Date(Date.UTC(year, monthIndex, 1)).getUTCDay()
  const daysInMonth = new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate()
  const totalCells = Math.ceil((firstDayOfWeek + daysInMonth) / 7) * 7

  const cells = []
  for (let i = 0; i < totalCells; i += 1) {
    const dayOffset = i - firstDayOfWeek + 1
    const cellDate = new Date(Date.UTC(year, monthIndex, dayOffset))
    const cellYear = cellDate.getUTCFullYear()
    const cellMonthIndex = cellDate.getUTCMonth()
    const cellDay = cellDate.getUTCDate()
    const dateStr = `${cellYear}-${pad2(cellMonthIndex + 1)}-${pad2(cellDay)}`

    cells.push({
      dateStr,
      dayNumber: cellDay,
      isCurrentMonth: cellYear === year && cellMonthIndex === monthIndex,
    })
  }
  return cells
}

export function toTimeInputValue(timeStr) {
  if (typeof timeStr !== 'string') return ''
  const match = /^(\d{2}):(\d{2})/.exec(timeStr.trim())
  if (!match) return ''
  return `${match[1]}:${match[2]}`
}

export function formatTimeDisplay(timeStr, locale) {
  if (typeof timeStr !== 'string') return ''
  const match = /^(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(timeStr.trim())
  if (!match) return timeStr

  const hours24 = Number(match[1])
  const mins = Number(match[2])
  if (hours24 < 0 || hours24 > 23 || mins < 0 || mins > 59) return timeStr

  try {
    return new Intl.DateTimeFormat(getIntlLocaleTag(locale), {
      hour: 'numeric',
      minute: '2-digit',
      timeZone: 'UTC',
    }).format(new Date(Date.UTC(2026, 0, 1, hours24, mins, 0)))
  } catch {
    const suffix = hours24 >= 12 ? 'PM' : 'AM'
    const hours12 = hours24 % 12 === 0 ? 12 : hours24 % 12
    return `${hours12}:${match[2]} ${suffix}`
  }
}

export function addOneHourToTime(timeStr) {
  const normalized = toTimeInputValue(timeStr)
  if (!normalized) return '10:00'
  const [hoursStr, minutesStr] = normalized.split(':')
  const hours = Number(hoursStr)
  const minutes = Number(minutesStr)
  if (hours >= 23) {
    return '23:59'
  }
  return `${pad2(hours + 1)}:${pad2(minutes)}`
}

export function sortEventsChronologically(events = []) {
  return [...events].sort((a, b) => {
    const aKey = a.start_at_utc || `${a.event_date || ''} ${a.start_time || ''}`
    const bKey = b.start_at_utc || `${b.event_date || ''} ${b.start_time || ''}`
    if (aKey < bKey) return -1
    if (aKey > bKey) return 1
    return (a.id || 0) - (b.id || 0)
  })
}

export function getSupportedTimezones(preferredZone) {
  let zones = []
  try {
    if (typeof Intl.supportedValuesOf === 'function') {
      zones = Intl.supportedValuesOf('timeZone')
    }
  } catch {
    zones = []
  }

  const merged = new Set([
    ...(preferredZone ? [preferredZone] : []),
    ...FALLBACK_TIMEZONES,
    ...zones,
  ])
  return Array.from(merged)
}

export function getEventStatusBadgeMeta(status, t = translateRuntime) {
  switch (status) {
    case 'confirmed':
      return {
        tone: 'green',
        label: t('calendar.eventStatuses.confirmed'),
        dotClass: 'bg-emerald-400',
        pillClass: 'bg-emerald-500/15 text-emerald-200 border-emerald-400/30',
      }
    case 'tentative':
      return {
        tone: 'amber',
        label: t('calendar.eventStatuses.tentative'),
        dotClass: 'bg-amber-400',
        pillClass: 'bg-amber-500/15 text-amber-200 border-amber-400/30',
      }
    case 'cancelled':
      return {
        tone: 'red',
        label: t('calendar.eventStatuses.cancelled'),
        dotClass: 'bg-rose-400',
        pillClass: 'bg-rose-500/15 text-rose-200 border-rose-400/30',
      }
    default:
      return {
        tone: 'slate',
        label: status || t('calendar.eventStatuses.scheduled'),
        dotClass: 'bg-slate-400',
        pillClass: 'bg-white/[0.08] text-slate-200 border-white/15',
      }
  }
}

export function getSuggestionStatusBadgeMeta(approvalStatus, t = translateRuntime) {
  switch (approvalStatus) {
    case 'pending':
      return { tone: 'amber', label: t('calendar.suggestions.statuses.pending') }
    case 'confirmed':
      return { tone: 'green', label: t('calendar.suggestions.statuses.confirmed') }
    case 'rejected':
      return { tone: 'slate', label: t('calendar.suggestions.statuses.rejected') }
    default:
      return { tone: 'slate', label: approvalStatus || t('common.unknown') }
  }
}

export function parseUtcTimestamp(utcTimestampStr) {
  if (typeof utcTimestampStr !== 'string' || !utcTimestampStr.trim()) return null
  const cleaned = utcTimestampStr.trim()
  const match = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?Z?$/.exec(
    cleaned
  )
  if (!match) {
    const parsed = new Date(cleaned)
    return Number.isNaN(parsed.getTime()) ? null : parsed
  }
  const [, yr, mo, dy, hr, mi, sc = '00'] = match
  return new Date(
    Date.UTC(Number(yr), Number(mo) - 1, Number(dy), Number(hr), Number(mi), Number(sc))
  )
}

export function formatUtcTimestampInTimezone(
  utcTimestampStr,
  timeZone = 'UTC',
  locale,
  t = translateRuntime
) {
  const dateObj = parseUtcTimestamp(utcTimestampStr)
  if (!dateObj) return utcTimestampStr || t('common.notAvailable')

  const tag = getIntlLocaleTag(locale, { gregorian: true })
  const formatWithZone = (tz) =>
    new Intl.DateTimeFormat(tag, {
      timeZone: tz,
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    }).format(dateObj)

  try {
    return formatWithZone(timeZone || 'UTC')
  } catch {
    return formatWithZone('UTC')
  }
}

export function formatUtcToDateTimePartsInTimezone(utcTimestampStr, timeZone = 'UTC') {
  const dateObj = parseUtcTimestamp(utcTimestampStr)
  if (!dateObj) return { dateStr: '', timeStr: '' }

  const extractParts = (tz) => {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: tz,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(dateObj)

    const map = {}
    for (const part of parts) {
      map[part.type] = part.value
    }
    const hour = map.hour === '24' ? '00' : map.hour
    return {
      dateStr: `${map.year}-${map.month}-${map.day}`,
      timeStr: `${hour}:${map.minute}`,
    }
  }

  try {
    return extractParts(timeZone || 'UTC')
  } catch {
    return extractParts('UTC')
  }
}

export function splitLocalDateTime(localDateTimeStr) {
  if (typeof localDateTimeStr !== 'string') return { dateStr: '', timeStr: '09:00' }
  const match = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/.exec(localDateTimeStr.trim())
  if (!match) return { dateStr: '', timeStr: '09:00' }
  return { dateStr: match[1], timeStr: match[2] }
}

export function getNotificationTypeMeta(notificationType, t = translateRuntime) {
  switch (notificationType) {
    case 'upcoming_meeting':
      return { tone: 'blue', label: t('notifications.center.types.upcoming_meeting') }
    case 'task_deadline':
      return { tone: 'amber', label: t('notifications.center.types.task_deadline') }
    case 'overdue_task':
      return { tone: 'red', label: t('notifications.center.types.overdue_task') }
    case 'follow_up':
      return { tone: 'blue', label: t('notifications.center.types.follow_up') }
    case 'meeting_update':
      return { tone: 'green', label: t('notifications.center.types.meeting_update') }
    case 'reminder':
      return { tone: 'slate', label: t('notifications.center.types.reminder') }
    case 'system':
      return { tone: 'slate', label: t('notifications.center.types.system') }
    default:
      return { tone: 'slate', label: notificationType || t('notifications.center.types.fallback') }
  }
}

export function getReminderStatusMeta(status, t = translateRuntime) {
  switch (status) {
    case 'pending':
      return { tone: 'amber', label: t('notifications.reminders.statuses.pending') }
    case 'sent':
      return { tone: 'blue', label: t('notifications.reminders.statuses.sent') }
    case 'completed':
      return { tone: 'green', label: t('notifications.reminders.statuses.completed') }
    case 'failed':
      return { tone: 'red', label: t('notifications.reminders.statuses.failed') }
    default:
      return { tone: 'slate', label: status || t('common.unknown') }
  }
}

export function getReminderTypeLabel(reminderType, t = translateRuntime) {
  switch (reminderType) {
    case 'upcoming_meeting':
      return t('notifications.reminders.types.upcoming_meeting')
    case 'action_item':
      return t('notifications.reminders.types.action_item')
    case 'task_deadline':
      return t('notifications.reminders.types.task_deadline')
    case 'overdue_task':
      return t('notifications.reminders.types.overdue_task')
    case 'follow_up':
      return t('notifications.reminders.types.follow_up')
    case 'next_meeting':
      return t('notifications.reminders.types.next_meeting')
    case 'custom':
      return t('notifications.reminders.types.custom')
    default:
      return reminderType || t('notifications.center.types.reminder')
  }
}
