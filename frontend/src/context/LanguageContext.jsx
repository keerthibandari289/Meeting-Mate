import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { useAuth } from '../hooks/useAuth'
import {
  SUPPORTED_LANGUAGES,
  createTranslator,
  englishDictionary,
  getCachedLocale,
  getTextDirection,
  isRtlLanguage,
  loadLocaleDictionary,
  normalizeLanguageCode,
  setRuntimeI18n,
} from '../i18n'
import { languageService } from '../services/languageService'
import { parseApiError } from '../utils/errorUtils'
import { getStoredPreferredLanguage, setStoredPreferredLanguage } from '../utils/tokenStorage'

const LanguageContext = createContext(null)

function resolveInitialLanguage(user) {
  return normalizeLanguageCode(user?.preferred_language || getStoredPreferredLanguage() || 'en')
}

export function LanguageProvider({ children }) {
  const { user, isAuthenticated, syncUser } = useAuth()

  const initialLanguage = resolveInitialLanguage(user)
  const [languages, setLanguages] = useState(SUPPORTED_LANGUAGES)
  const [languagesLoading, setLanguagesLoading] = useState(true)
  const [languagesError, setLanguagesError] = useState('')
  const [isUpdatingLanguage, setIsUpdatingLanguage] = useState(false)

  const [uiLanguage, setUiLanguage] = useState(initialLanguage)
  const [dictionary, setDictionary] = useState(() => getCachedLocale(initialLanguage) || englishDictionary)

  const switchSeqRef = useRef(0)
  const activeLangRef = useRef(uiLanguage)
  activeLangRef.current = uiLanguage

  const loadLanguages = useCallback(async () => {
    setLanguagesLoading(true)
    setLanguagesError('')
    try {
      const res = await languageService.listLanguages()
      const list = Array.isArray(res?.languages)
        ? res.languages
        : Array.isArray(res)
          ? res
          : []
      setLanguages(list.length > 0 ? list : SUPPORTED_LANGUAGES)
    } catch (err) {
      setLanguages(SUPPORTED_LANGUAGES)
      setLanguagesError(parseApiError(err, 'errors.languagesLoadFailed').message)
    } finally {
      setLanguagesLoading(false)
    }
  }, [])

  useEffect(() => {
    loadLanguages()
  }, [loadLanguages])

  const applyLocaleState = useCallback(async (targetCode) => {
    const normalized = normalizeLanguageCode(targetCode)
    const seq = ++switchSeqRef.current

    const cached = getCachedLocale(normalized)
    let resolvedDict = cached
    if (!resolvedDict) {
      resolvedDict = await loadLocaleDictionary(normalized)
      if (switchSeqRef.current !== seq) {
        return false
      }
    }

    setUiLanguage(normalized)
    setDictionary(resolvedDict)
    setRuntimeI18n(normalized, resolvedDict)
    setStoredPreferredLanguage(normalized)
    return true
  }, [])

  // Initial dictionary hydration & document lang/dir sync
  useEffect(() => {
    const direction = getTextDirection(uiLanguage)
    document.documentElement.lang = uiLanguage
    document.documentElement.dir = direction
    setRuntimeI18n(uiLanguage, dictionary)
  }, [uiLanguage, dictionary])

  // Ensure initial stored/user locale is loaded on mount (for non-English initial sessions)
  useEffect(() => {
    if (!getCachedLocale(uiLanguage)) {
      applyLocaleState(uiLanguage)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Sync UI language whenever authenticated user's backend preferred_language changes (e.g., on login)
  useEffect(() => {
    if (!isAuthenticated || !user?.preferred_language) {
      return
    }
    const backendCode = normalizeLanguageCode(user.preferred_language)
    if (backendCode !== activeLangRef.current) {
      applyLocaleState(backendCode)
    }
  }, [isAuthenticated, user?.preferred_language, applyLocaleState])

  const updatePreferredLanguage = useCallback(
    async (languageCode, { persistBackend = true } = {}) => {
      const nextCode = normalizeLanguageCode(languageCode)
      const previousCode = activeLangRef.current

      await applyLocaleState(nextCode)

      if (!persistBackend || !isAuthenticated || !user?.id) {
        return { preferred_language: nextCode }
      }

      setIsUpdatingLanguage(true)
      try {
        const res = await languageService.updateUserLanguage(user.id, nextCode)
        const updatedUser = res?.user || {
          ...user,
          preferred_language: res?.preferred_language || nextCode,
        }
        syncUser(updatedUser)
        setStoredPreferredLanguage(updatedUser.preferred_language || nextCode)
        return res
      } catch (err) {
        if (previousCode && previousCode !== nextCode) {
          await applyLocaleState(previousCode)
        }
        throw err
      } finally {
        setIsUpdatingLanguage(false)
      }
    },
    [applyLocaleState, isAuthenticated, user, syncUser]
  )

  const t = useMemo(() => createTranslator(uiLanguage, dictionary), [uiLanguage, dictionary])
  const direction = useMemo(() => getTextDirection(uiLanguage), [uiLanguage])
  const isRtl = useMemo(() => isRtlLanguage(uiLanguage), [uiLanguage])
  const currentLanguageName = useMemo(() => {
    const match = languages.find((item) => item.code?.toLowerCase() === uiLanguage)
    return match?.name || uiLanguage.toUpperCase()
  }, [languages, uiLanguage])

  const value = useMemo(
    () => ({
      languages,
      languagesLoading,
      languagesError,
      reloadLanguages: loadLanguages,
      preferredLanguage: uiLanguage,
      uiLanguage,
      language: uiLanguage,
      currentLanguageName,
      direction,
      isRtl,
      isUpdatingLanguage,
      updatePreferredLanguage,
      t,
    }),
    [
      languages,
      languagesLoading,
      languagesError,
      loadLanguages,
      uiLanguage,
      currentLanguageName,
      direction,
      isRtl,
      isUpdatingLanguage,
      updatePreferredLanguage,
      t,
    ]
  )

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}

export function useLanguage() {
  const ctx = useContext(LanguageContext)
  if (!ctx) {
    throw new Error('useLanguage must be used inside a LanguageProvider')
  }
  return ctx
}
