import en from './locales/en.js'

export const SUPPORTED_LANGUAGES = [
  { code: 'en', name: 'English' },
  { code: 'te', name: 'Telugu' },
  { code: 'hi', name: 'Hindi' },
  { code: 'ta', name: 'Tamil' },
  { code: 'kn', name: 'Kannada' },
  { code: 'ml', name: 'Malayalam' },
  { code: 'bn', name: 'Bengali' },
  { code: 'mr', name: 'Marathi' },
  { code: 'gu', name: 'Gujarati' },
  { code: 'pa', name: 'Punjabi' },
  { code: 'ur', name: 'Urdu' },
  { code: 'or', name: 'Odia' },
  { code: 'as', name: 'Assamese' },
  { code: 'es', name: 'Spanish' },
  { code: 'fr', name: 'French' },
  { code: 'de', name: 'German' },
  { code: 'pt', name: 'Portuguese' },
  { code: 'it', name: 'Italian' },
  { code: 'ru', name: 'Russian' },
  { code: 'ar', name: 'Arabic' },
  { code: 'zh', name: 'Chinese' },
  { code: 'ja', name: 'Japanese' },
  { code: 'ko', name: 'Korean' },
  { code: 'id', name: 'Indonesian' },
  { code: 'tr', name: 'Turkish' },
  { code: 'th', name: 'Thai' },
  { code: 'vi', name: 'Vietnamese' },
  { code: 'nl', name: 'Dutch' },
  { code: 'pl', name: 'Polish' },
  { code: 'el', name: 'Greek' },
  { code: 'he', name: 'Hebrew' },
  { code: 'fa', name: 'Persian' },
  { code: 'sw', name: 'Swahili' },
  { code: 'uk', name: 'Ukrainian' },
  { code: 'ro', name: 'Romanian' },
]

export const SUPPORTED_LANGUAGE_CODE_SET = new Set(SUPPORTED_LANGUAGES.map((l) => l.code))
export const RTL_LANGUAGE_CODES = new Set(['ar', 'ur', 'he', 'fa'])

const LOCALE_LOADERS = {
  en: async () => en,
  te: () => import('./locales/te.js').then((m) => m.default),
  hi: () => import('./locales/hi.js').then((m) => m.default),
  ta: () => import('./locales/ta.js').then((m) => m.default),
  kn: () => import('./locales/kn.js').then((m) => m.default),
  ml: () => import('./locales/ml.js').then((m) => m.default),
  bn: () => import('./locales/bn.js').then((m) => m.default),
  mr: () => import('./locales/mr.js').then((m) => m.default),
  gu: () => import('./locales/gu.js').then((m) => m.default),
  pa: () => import('./locales/pa.js').then((m) => m.default),
  ur: () => import('./locales/ur.js').then((m) => m.default),
  or: () => import('./locales/or.js').then((m) => m.default),
  as: () => import('./locales/as.js').then((m) => m.default),
  es: () => import('./locales/es.js').then((m) => m.default),
  fr: () => import('./locales/fr.js').then((m) => m.default),
  de: () => import('./locales/de.js').then((m) => m.default),
  pt: () => import('./locales/pt.js').then((m) => m.default),
  it: () => import('./locales/it.js').then((m) => m.default),
  ru: () => import('./locales/ru.js').then((m) => m.default),
  ar: () => import('./locales/ar.js').then((m) => m.default),
  zh: () => import('./locales/zh.js').then((m) => m.default),
  ja: () => import('./locales/ja.js').then((m) => m.default),
  ko: () => import('./locales/ko.js').then((m) => m.default),
  id: () => import('./locales/id.js').then((m) => m.default),
  tr: () => import('./locales/tr.js').then((m) => m.default),
  th: () => import('./locales/th.js').then((m) => m.default),
  vi: () => import('./locales/vi.js').then((m) => m.default),
  nl: () => import('./locales/nl.js').then((m) => m.default),
  pl: () => import('./locales/pl.js').then((m) => m.default),
  el: () => import('./locales/el.js').then((m) => m.default),
  he: () => import('./locales/he.js').then((m) => m.default),
  fa: () => import('./locales/fa.js').then((m) => m.default),
  sw: () => import('./locales/sw.js').then((m) => m.default),
  uk: () => import('./locales/uk.js').then((m) => m.default),
  ro: () => import('./locales/ro.js').then((m) => m.default),
}

const localeCache = new Map([['en', en]])
const pendingLoads = new Map()

let runtimeLanguage = 'en'
let runtimeDictionary = en

export function normalizeLanguageCode(code) {
  if (typeof code !== 'string') return 'en'
  const normalized = code.trim().toLowerCase()
  return SUPPORTED_LANGUAGE_CODE_SET.has(normalized) ? normalized : 'en'
}

export function isRtlLanguage(code) {
  return RTL_LANGUAGE_CODES.has(normalizeLanguageCode(code))
}

export function getTextDirection(code) {
  return isRtlLanguage(code) ? 'rtl' : 'ltr'
}

export function getCachedLocale(code) {
  const normalized = normalizeLanguageCode(code)
  return localeCache.get(normalized) || null
}

export async function loadLocaleDictionary(code) {
  const normalized = normalizeLanguageCode(code)
  if (localeCache.has(normalized)) {
    return localeCache.get(normalized)
  }
  if (pendingLoads.has(normalized)) {
    return pendingLoads.get(normalized)
  }

  const loader = LOCALE_LOADERS[normalized] || LOCALE_LOADERS.en
  const promise = Promise.resolve()
    .then(() => loader())
    .then((dict) => {
      const resolved = dict && typeof dict === 'object' ? dict : en
      localeCache.set(normalized, resolved)
      return resolved
    })
    .catch(() => en)
    .finally(() => {
      pendingLoads.delete(normalized)
    })

  pendingLoads.set(normalized, promise)
  return promise
}

function getNestedValue(obj, path) {
  if (!obj || typeof obj !== 'object' || typeof path !== 'string') return undefined
  const segments = path.split('.')
  let current = obj
  for (const seg of segments) {
    if (current == null || typeof current !== 'object') return undefined
    current = current[seg]
  }
  return current
}

function resolvePluralCategory(locale, count) {
  try {
    const rule = new Intl.PluralRules(normalizeLanguageCode(locale)).select(count)
    return rule === 'one' ? 'one' : 'other'
  } catch {
    return count === 1 ? 'one' : 'other'
  }
}

function interpolate(template, params) {
  if (typeof template !== 'string') return ''
  if (!params || typeof params !== 'object') return template
  return template.replace(/\{\{(\w+)\}\}/g, (match, key) => {
    const val = params[key]
    return val === undefined || val === null ? '' : String(val)
  })
}

export function translateFromDictionary(dictionary, locale, key, params = {}) {
  const safeLocale = normalizeLanguageCode(locale)
  const dict = dictionary || en
  const hasCount = typeof params?.count === 'number' && Number.isFinite(params.count)

  let raw
  if (hasCount) {
    const pluralKey = `${key}_${resolvePluralCategory(safeLocale, params.count)}`
    raw = getNestedValue(dict, pluralKey)
    if (typeof raw !== 'string') {
      raw = getNestedValue(en, pluralKey)
    }
    if (typeof raw !== 'string') {
      const otherKey = `${key}_other`
      raw = getNestedValue(dict, otherKey)
      if (typeof raw !== 'string') {
        raw = getNestedValue(en, otherKey)
      }
    }
  }

  if (typeof raw !== 'string') {
    raw = getNestedValue(dict, key)
  }
  if (typeof raw !== 'string') {
    raw = getNestedValue(en, key)
  }
  if (typeof raw !== 'string') {
    return typeof params?.defaultValue === 'string' ? interpolate(params.defaultValue, params) : key
  }

  return interpolate(raw, params)
}

export function createTranslator(locale = 'en', dictionary = en) {
  const safeLocale = normalizeLanguageCode(locale)
  const safeDict = dictionary || localeCache.get(safeLocale) || en
  return (key, params) => translateFromDictionary(safeDict, safeLocale, key, params)
}

export function setRuntimeI18n(locale, dictionary) {
  const safeLocale = normalizeLanguageCode(locale)
  runtimeLanguage = safeLocale
  runtimeDictionary = dictionary || localeCache.get(safeLocale) || en
}

export function getRuntimeLanguage() {
  return runtimeLanguage
}

export function translateRuntime(key, params) {
  return translateFromDictionary(runtimeDictionary, runtimeLanguage, key, params)
}

export { en as englishDictionary }
