import { getRuntimeLanguage, normalizeLanguageCode, translateRuntime } from './index.js'

const GREGORIAN_CALENDAR_LANGUAGES = new Set(['ar', 'fa', 'he', 'th'])

export function getIntlLocaleTag(code, { gregorian = false } = {}) {
  const normalized = normalizeLanguageCode(code || getRuntimeLanguage())
  if (gregorian && GREGORIAN_CALENDAR_LANGUAGES.has(normalized)) {
    return `${normalized}-u-ca-gregory`
  }
  return normalized
}

export function formatLocalizedNumber(value, locale, options) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return String(value ?? '')
  }
  const tag = getIntlLocaleTag(locale)
  try {
    return new Intl.NumberFormat(tag, options).format(value)
  } catch {
    return new Intl.NumberFormat('en', options).format(value)
  }
}

export function formatLocalizedDateTime(dateInput, locale, options = {}) {
  if (!dateInput) return ''
  const dateObj = dateInput instanceof Date ? dateInput : new Date(dateInput)
  if (Number.isNaN(dateObj.getTime())) return ''
  const tag = getIntlLocaleTag(locale, { gregorian: true })
  try {
    return new Intl.DateTimeFormat(tag, options).format(dateObj)
  } catch {
    return new Intl.DateTimeFormat('en-US', options).format(dateObj)
  }
}

export function getLocalizedWeekdayLabels(locale, format = 'short') {
  // Jan 4, 2026 was Sunday
  const labels = []
  for (let i = 0; i < 7; i += 1) {
    const dt = new Date(Date.UTC(2026, 0, 4 + i))
    labels.push(formatLocalizedDateTime(dt, locale, { weekday: format, timeZone: 'UTC' }))
  }
  return labels
}

export function formatLocalizedFileSize(bytes, locale) {
  if (typeof bytes !== 'number' || Number.isNaN(bytes) || bytes < 0) {
    return `${formatLocalizedNumber(0, locale)} B`
  }
  if (bytes < 1000) {
    return `${formatLocalizedNumber(bytes, locale)} B`
  }
  if (bytes < 1000 * 1000) {
    return `${formatLocalizedNumber(bytes / 1000, locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} KB`
  }
  if (bytes < 1000 * 1000 * 1000) {
    return `${formatLocalizedNumber(bytes / (1000 * 1000), locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} MB`
  }
  return `${formatLocalizedNumber(bytes / (1000 * 1000 * 1000), locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} GB`
}

export function formatLocalizedDuration(seconds, locale, t = translateRuntime) {
  if (typeof seconds !== 'number' || Number.isNaN(seconds) || seconds < 0) {
    return null
  }
  const total = Math.round(seconds)
  const mins = Math.floor(total / 60)
  const secs = total % 60
  const secStr = formatLocalizedNumber(secs, locale)
  if (mins === 0) {
    return t('common.secondsShort', { seconds: secStr })
  }
  const minStr = formatLocalizedNumber(mins, locale)
  return t('common.minutesSeconds', { minutes: minStr, seconds: secStr })
}
