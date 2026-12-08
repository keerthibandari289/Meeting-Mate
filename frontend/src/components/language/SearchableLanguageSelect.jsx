import { useEffect, useMemo, useRef, useState } from 'react'
import { Check, ChevronDown, Globe, RefreshCw, Search } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'

export function SearchableLanguageSelect({
  id = 'language-select',
  label,
  languages = [],
  value = '',
  onChange,
  disabled = false,
  loading = false,
  error = '',
  onRetry,
  placeholder,
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const containerRef = useRef(null)
  const searchInputRef = useRef(null)

  const resolvedLabel = label !== undefined ? label : t('languageSelect.defaultLabel')
  const resolvedPlaceholder = placeholder || t('languageSelect.defaultPlaceholder')

  useEffect(() => {
    if (!open) return undefined
    const handleClickOutside = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false)
      }
    }
    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    window.addEventListener('keydown', handleEscape)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      window.removeEventListener('keydown', handleEscape)
    }
  }, [open])

  useEffect(() => {
    if (open) {
      setQuery('')
      window.setTimeout(() => searchInputRef.current?.focus(), 0)
    }
  }, [open])

  const selectedLanguage = useMemo(
    () => languages.find((lang) => lang.code === value) || null,
    [languages, value]
  )

  const filteredLanguages = useMemo(() => {
    const clean = query.trim().toLowerCase()
    if (!clean) return languages
    return languages.filter(
      (lang) =>
        lang.name.toLowerCase().includes(clean) ||
        lang.code.toLowerCase().includes(clean)
    )
  }, [languages, query])

  const isUnavailable = !loading && languages.length === 0

  return (
    <div ref={containerRef} className="relative space-y-1.5">
      {resolvedLabel && (
        <label htmlFor={id} className="block text-xs font-semibold uppercase tracking-wide text-slate-300">
          {resolvedLabel}
        </label>
      )}

      <button
        id={id}
        type="button"
        disabled={disabled || loading || isUnavailable}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="flex h-10 w-full items-center justify-between gap-2 rounded-xl border border-white/12 bg-[#090F24]/90 px-3.5 text-start text-sm text-slate-100 transition-all hover:border-white/25 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:cursor-not-allowed disabled:opacity-55"
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <Globe className="h-4 w-4 shrink-0 text-cyan-400" aria-hidden="true" />
          <span className="truncate">
            {loading
              ? t('languageSelect.loading')
              : selectedLanguage
                ? `${selectedLanguage.name} (${selectedLanguage.code.toUpperCase()})`
                : isUnavailable
                  ? t('languageSelect.noLanguages')
                  : value
                    ? t('languageSelect.unsupportedCode', { code: value })
                    : resolvedPlaceholder}
          </span>
        </span>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-slate-400 transition-transform duration-150 ${
            open ? 'rotate-180 text-cyan-300' : ''
          }`}
          aria-hidden="true"
        />
      </button>

      {error && (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs text-rose-200">
          <span>{error}</span>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1 font-semibold text-rose-100 hover:underline"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              <span>{t('common.retry')}</span>
            </button>
          )}
        </div>
      )}

      {!error && isUnavailable && (
        <p className="text-xs text-amber-300">{t('languageSelect.unavailableNotice')}</p>
      )}

      {open && !isUnavailable && (
        <div className="mm-scale-in absolute z-30 mt-1.5 w-full rounded-2xl border border-white/15 bg-[#0C132D]/95 p-2 shadow-2xl shadow-black/70 backdrop-blur-2xl">
          <div className="relative mb-2">
            <Search
              className="pointer-events-none absolute start-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              ref={searchInputRef}
              id={id ? `${id}-filter` : 'language-filter-search'}
              name="language_filter"
              type="search"
              aria-label={t('languageSelect.filterAria')}
              placeholder={t('languageSelect.filterPlaceholder')}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="h-9 w-full rounded-xl border border-white/12 bg-[#070B1E] ps-8 pe-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            />
          </div>

          <ul
            role="listbox"
            aria-label={resolvedLabel}
            className="max-h-56 overflow-y-auto divide-y divide-white/[0.04] text-sm"
          >
            {filteredLanguages.length === 0 ? (
              <li className="px-3 py-4 text-center text-xs text-slate-400">
                {t('languageSelect.noMatch', { query: query.trim() })}
              </li>
            ) : (
              filteredLanguages.map((lang) => {
                const isSelected = lang.code === value
                return (
                  <li key={lang.code} role="option" aria-selected={isSelected}>
                    <button
                      type="button"
                      onClick={() => {
                        onChange?.(lang.code)
                        setOpen(false)
                      }}
                      className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-start text-xs transition-colors ${
                        isSelected
                          ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/15 font-semibold text-cyan-200'
                          : 'text-slate-300 hover:bg-white/[0.07] hover:text-white'
                      }`}
                    >
                      <span>
                        {lang.name}{' '}
                        <span className="ms-1 text-[11px] uppercase text-slate-400">
                          ({lang.code})
                        </span>
                      </span>
                      {isSelected && <Check className="h-3.5 w-3.5 text-cyan-300" aria-hidden="true" />}
                    </button>
                  </li>
                )
              })
            )}
          </ul>
        </div>
      )}
    </div>
  )
}
