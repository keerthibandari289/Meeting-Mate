import test from 'node:test'
import assert from 'node:assert/strict'
import {
  SUPPORTED_LANGUAGES,
  RTL_LANGUAGE_CODES,
  normalizeLanguageCode,
  isRtlLanguage,
  getTextDirection,
  loadLocaleDictionary,
  translateFromDictionary,
  createTranslator,
  englishDictionary,
} from '../src/i18n/index.js'
import {
  formatLocalizedNumber,
  formatLocalizedDateTime,
  getLocalizedWeekdayLabels,
  formatLocalizedFileSize,
  formatLocalizedDuration,
} from '../src/i18n/formatters.js'

function flattenKeys(obj, prefix = '') {
  const result = {}
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      Object.assign(result, flattenKeys(value, path))
    } else {
      result[path] = value
    }
  }
  return result
}

function extractPlaceholders(str) {
  const matches = str.match(/\{\{(\w+)\}\}/g) || []
  return matches.sort()
}

const enFlat = flattenKeys(englishDictionary)
const enKeys = Object.keys(enFlat).sort()

// Short universal technical strings allowed to match English verbatim
const ALLOWED_IDENTICAL_KEYS = new Set([
  'common.appName',
  'common.audioNumber',
  'common.secondsShort',
  'common.minutesSeconds',
  'auth.login.emailPlaceholder',
  'auth.register.emailPlaceholder',
  'auth.forgotPassword.emailPlaceholder',
  'auth.layout.highlight1Title',
  'auth.layout.interfaceLanguage',
  'meetings.card.openDetails',
  'tts.formatOptions.mp3',
  'tts.formatOptions.wav',
  'audioPlayer.rateOption',
  'calendar.suggestions.extractButton',
])

test('SUPPORTED_LANGUAGES includes all 35 unique language codes', () => {
  assert.equal(SUPPORTED_LANGUAGES.length, 35)
  const codes = new Set(SUPPORTED_LANGUAGES.map((l) => l.code))
  assert.equal(codes.size, 35)
  assert.ok(codes.has('en'))
  assert.ok(codes.has('te'))
  assert.ok(codes.has('hi'))
  assert.ok(codes.has('ml'))
  assert.ok(codes.has('ar'))
})

test('RTL detection and normalization work cleanly', () => {
  for (const rtl of ['ar', 'ur', 'he', 'fa', ' AR ']) {
    assert.equal(isRtlLanguage(rtl), true)
    assert.equal(getTextDirection(rtl), 'rtl')
  }
  for (const ltr of ['en', 'te', 'hi', 'ml', 'fr', 'unknown-xx', null, undefined]) {
    assert.equal(isRtlLanguage(ltr), false)
    assert.equal(getTextDirection(ltr), 'ltr')
  }
  assert.equal(RTL_LANGUAGE_CODES.size, 4)
  assert.equal(normalizeLanguageCode(' TE '), 'te')
  assert.equal(normalizeLanguageCode('xx'), 'en')
})

test('Every one of the 35 locales matches en.js schema, placeholders, and has complete translations', async () => {
  const issues = []
  for (const { code, name } of SUPPORTED_LANGUAGES) {
    const dict = await loadLocaleDictionary(code)
    assert.ok(dict && typeof dict === 'object', `${code} (${name}) dictionary failed to load`)

    const flat = flattenKeys(dict)
    const keys = Object.keys(flat).sort()

    const missing = enKeys.filter((k) => !(k in flat))
    const extra = keys.filter((k) => !(k in enFlat))

    if (missing.length > 0) issues.push(`${code} (${name}) missing keys: ${missing.join(', ')}`)
    if (extra.length > 0) issues.push(`${code} (${name}) extra keys: ${extra.join(', ')}`)

    let untranslatedCount = 0
    const untranslatedSample = []

    for (const key of enKeys) {
      if (!(key in flat)) continue
      const value = flat[key]
      if (typeof value !== 'string' || value.trim().length === 0) {
        issues.push(`${code}.${key} must be a non-empty string`)
        continue
      }

      const expectedVars = extractPlaceholders(enFlat[key])
      const actualVars = extractPlaceholders(value)
      if (JSON.stringify(actualVars) !== JSON.stringify(expectedVars)) {
        issues.push(
          `${code}.${key} placeholder mismatch: expected ${JSON.stringify(expectedVars)}, got ${JSON.stringify(actualVars)}`,
        )
      }

      if (code !== 'en' && !ALLOWED_IDENTICAL_KEYS.has(key) && value === enFlat[key]) {
        untranslatedCount += 1
        if (untranslatedSample.length < 5) {
          untranslatedSample.push(key)
        }
      }
    }

    // Even languages that borrow many UI terms (e.g. 'Dashboard', 'Status', 'Audio') must translate >= 92% of keys
    const translatedPct = ((enKeys.length - untranslatedCount) / enKeys.length) * 100
    if (translatedPct < 92) {
      issues.push(
        `${code} (${name}) translation coverage too low (${translatedPct.toFixed(1)}%). Sample matching English: ${untranslatedSample.join(', ')}`,
      )
    }
  }
  assert.deepEqual(issues, [], `Locale parity issues found:\n${issues.join('\n')}`)
})

test('Pluralization, interpolation, missing-key fallback, and unknown locale fallback', async () => {
  const teDict = await loadLocaleDictionary('te')
  const tTe = createTranslator('te', teDict)

  // Interpolation + translation
  assert.notEqual(tTe('dashboard.welcomeBack', { name: 'Keerthi' }), 'Welcome back, Keerthi')
  assert.ok(tTe('dashboard.welcomeBack', { name: 'Keerthi' }).includes('Keerthi'))

  // Pluralization
  const oneNotif = tTe('topbar.notificationsTitle', { count: 1 })
  const manyNotif = tTe('topbar.notificationsTitle', { count: 5 })
  assert.ok(oneNotif.includes('1'))
  assert.ok(manyNotif.includes('5'))

  // Missing key falls back to English if partial dict, or key itself if completely absent
  const partialDict = { common: { save: 'సేవ్' } }
  assert.equal(translateFromDictionary(partialDict, 'te', 'common.save'), 'సేవ్')
  assert.equal(translateFromDictionary(partialDict, 'te', 'common.cancel'), 'Cancel')
  assert.equal(translateFromDictionary(partialDict, 'te', 'non.existent.key'), 'non.existent.key')

  // Unknown locale safely loads English
  const fallbackDict = await loadLocaleDictionary('zz')
  assert.equal(fallbackDict.common.save, 'Save')
})

test('Intl formatters format dates, numbers, file sizes, durations, and weekdays for all 35 locales', () => {
  const sampleDate = '2026-06-15T14:30:00Z'
  for (const { code } of SUPPORTED_LANGUAGES) {
    const num = formatLocalizedNumber(1234, code)
    assert.ok(typeof num === 'string' && num.length > 0)

    const dt = formatLocalizedDateTime(sampleDate, code, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      timeZone: 'UTC',
    })
    assert.ok(typeof dt === 'string' && dt.length > 0)

    const weekdays = getLocalizedWeekdayLabels(code, 'short')
    assert.equal(weekdays.length, 7)

    const size = formatLocalizedFileSize(2500000, code)
    assert.ok(size.includes('MB'))

    const dur = formatLocalizedDuration(125, code)
    assert.ok(typeof dur === 'string' && dur.length > 0)
  }

  // Ensure Gregorian-tagged locales (ar, fa, he, th) still resolve localized weekday labels instead of falling back to English
  const enWeekdays = getLocalizedWeekdayLabels('en', 'short')
  for (const gregCode of ['ar', 'fa', 'he', 'th', 'te', 'hi']) {
    const localized = getLocalizedWeekdayLabels(gregCode, 'short')
    assert.notDeepEqual(localized, enWeekdays, `${gregCode} weekday labels must not fall back to English`)
  }
})
