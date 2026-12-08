import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Columns2,
  Database,
  Languages,
  Maximize2,
  Minimize2,
  RefreshCw,
  Sparkles,
} from 'lucide-react'
import { useLanguage } from '../../context/LanguageContext'
import { meetingService } from '../../services/meetingService'
import { parseApiError } from '../../utils/errorUtils'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'
import { StatusBadge } from '../common/StatusBadge'
import { SearchableLanguageSelect } from '../language/SearchableLanguageSelect'
import { CopyButton } from './CopyButton'

function formatEtaDuration(seconds) {
  const num = Number(seconds)
  if (!Number.isFinite(num) || num <= 0) return ''
  const rounded = Math.max(1, Math.ceil(num))
  if (rounded < 60) return `${rounded}s`
  const mins = Math.floor(rounded / 60)
  const secs = rounded % 60
  return secs > 0 ? `${mins}m ${secs}s` : `${mins}m`
}

export function MeetingTranslationSection({
  meetingId,
  originalTranscript = '',
  originalLanguageCode = null,
}) {
  const {
    languages,
    languagesLoading,
    languagesError,
    reloadLanguages,
    preferredLanguage,
    t,
  } = useLanguage()

  const [targetLanguage, setTargetLanguage] = useState('')
  const [translationResult, setTranslationResult] = useState(null)
  const [checkingCache, setCheckingCache] = useState(false)
  const [translating, setTranslating] = useState(false)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState('')
  const [viewMode, setViewMode] = useState('split') // split | translated | original
  const [expandedText, setExpandedText] = useState(false)
  const [showTranslatedInsights, setShowTranslatedInsights] = useState(false)
  const lookupSeqRef = useRef(0)
  const pollTimerRef = useRef(null)
  const jobSeqRef = useRef(0)

  const clearPollTimer = useCallback(() => {
    if (pollTimerRef.current) {
      window.clearTimeout(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }, [])

  useEffect(() => {
    return () => {
      jobSeqRef.current += 1
      clearPollTimer()
    }
  }, [clearPollTimer])

  // Initialize default target language from user's preference once backend list arrives
  useEffect(() => {
    if (languages.length === 0) return
    setTargetLanguage((prev) => {
      if (prev && languages.some((lang) => lang.code === prev)) return prev
      if (preferredLanguage && languages.some((lang) => lang.code === preferredLanguage)) {
        return preferredLanguage
      }
      return languages[0].code
    })
  }, [languages, preferredLanguage])

  const hasTranscript = Boolean(originalTranscript && originalTranscript.trim())

  // Check SQLite saved translation cache without triggering unnecessary AI requests
  const checkSavedTranslation = useCallback(
    async (langCode) => {
      const requestSeq = ++lookupSeqRef.current
      if (!meetingId || !langCode || !hasTranscript) {
        setTranslationResult(null)
        setCheckingCache(false)
        return
      }
      setCheckingCache(true)
      setError('')
      setProgress(null)
      clearPollTimer()
      try {
        const cachedData = await meetingService.getMeetingTranslation(meetingId, {
          language: langCode,
          autoTranslate: false,
        })
        if (lookupSeqRef.current !== requestSeq) return
        setTranslationResult(cachedData)
      } catch (err) {
        if (lookupSeqRef.current !== requestSeq) return
        const parsed = parseApiError(err)
        if (parsed.status === 404) {
          setTranslationResult(null)
        } else {
          setTranslationResult(null)
          setError(parsed.message)
        }
      } finally {
        if (lookupSeqRef.current === requestSeq) {
          setCheckingCache(false)
        }
      }
    },
    [meetingId, hasTranscript, clearPollTimer]
  )

  useEffect(() => {
    if (targetLanguage && hasTranscript) {
      checkSavedTranslation(targetLanguage)
    } else {
      setTranslationResult(null)
    }
  }, [targetLanguage, hasTranscript, checkSavedTranslation])

  const handleTranslate = async (forceRefresh = false, retryFailed = false) => {
    setError('')
    clearPollTimer()

    if (!hasTranscript) {
      setError(t('translation.needTranscriptError'))
      return
    }
    if (!targetLanguage) {
      setError(t('translation.selectTargetError'))
      return
    }
    const isSupported = languages.some((lang) => lang.code === targetLanguage)
    if (!isSupported) {
      setError(t('translation.unsupportedCodeError', { code: targetLanguage }))
      return
    }

    const activeSeq = ++jobSeqRef.current
    const langName =
      languages.find((l) => l.code === targetLanguage)?.name || targetLanguage.toUpperCase()

    setTranslating(true)
    setProgress({
      status: 'started',
      language_code: targetLanguage,
      language_name: langName,
      current_chunk: 1,
      completed_chunks: 0,
      total_chunks: 0,
      percent: 0,
      can_retry: false,
    })

    const pollNext = async () => {
      if (jobSeqRef.current !== activeSeq) return
      try {
        const snap = await meetingService.getTranslationProgress(meetingId, {
          language: targetLanguage,
        })
        if (jobSeqRef.current !== activeSeq) return

        setProgress(snap)
        if (snap.status === 'completed') {
          if (snap.result) {
            setTranslationResult(snap.result)
          }
          setTranslating(false)
          return
        }
        if (snap.status === 'failed') {
          setError(snap.error || t('translation.failedError'))
          setTranslating(false)
          return
        }

        const nextIntervalMs = snap.status === 'started' ? 750 : 900
        pollTimerRef.current = window.setTimeout(pollNext, nextIntervalMs)
      } catch (err) {
        if (jobSeqRef.current !== activeSeq) return
        setError(parseApiError(err, 'translation.failedError').message)
        setTranslating(false)
      }
    }

    try {
      const initial = await meetingService.startMeetingTranslation(meetingId, {
        targetLanguage,
        forceRefresh,
        retryFailed,
      })
      if (jobSeqRef.current !== activeSeq) return

      setProgress(initial)
      if (initial.status === 'completed' && initial.result) {
        setTranslationResult(initial.result)
        setTranslating(false)
        return
      }
      if (initial.status === 'failed') {
        setError(initial.error || t('translation.failedError'))
        setTranslating(false)
        return
      }

      pollTimerRef.current = window.setTimeout(pollNext, 700)
    } catch (err) {
      if (jobSeqRef.current !== activeSeq) return
      setProgress(null)
      setError(parseApiError(err, 'translation.failedError').message)
      setTranslating(false)
    }
  }

  const selectedLanguageMeta = useMemo(
    () => languages.find((lang) => lang.code === targetLanguage) || null,
    [languages, targetLanguage]
  )

  const translatedTranscript = translationResult?.translated?.transcript || ''
  const translatedSummary = translationResult?.translated?.summary || ''
  const translatedKeyPoints = translationResult?.translated?.key_points || []
  const translatedActions = translationResult?.translated?.action_items || []
  const translatedDecisions = translationResult?.translated?.decisions || []
  const translatedFollowUps = translationResult?.translated?.follow_ups || []

  return (
    <Card className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-indigo-400/30 bg-indigo-500/15 text-indigo-300">
            <Languages className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h3 className="font-display text-base font-semibold text-white">
              {t('translation.title')}
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              {t('translation.subtitle')}
            </p>
          </div>
        </div>

        {translationResult && (
          <StatusBadge tone={translationResult.cached ? 'green' : 'blue'}>
            {translationResult.cached ? (
              <span className="inline-flex items-center gap-1">
                <Database className="h-3 w-3" aria-hidden="true" />
                {t('translation.cachedBadge')}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                {t('translation.newBadge')}
              </span>
            )}
          </StatusBadge>
        )}
      </div>

      <div className="grid gap-4 rounded-xl border border-white/[0.08] bg-[#080E23]/75 p-4 sm:grid-cols-12 sm:items-end">
        <div className="sm:col-span-7">
          <SearchableLanguageSelect
            id="meeting-translation-language"
            label={t('translation.targetLanguageLabel')}
            languages={languages}
            value={targetLanguage}
            loading={languagesLoading}
            disabled={translating || !hasTranscript}
            error={languagesError}
            onRetry={reloadLanguages}
            onChange={(code) => {
              setTargetLanguage(code)
              setError('')
            }}
          />
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:col-span-5 sm:justify-end">
          <Button
            onClick={() => handleTranslate(false)}
            loading={translating}
            disabled={!hasTranscript || !targetLanguage || languages.length === 0 || translating}
            className="w-full sm:w-auto"
          >
            <Languages className="h-4 w-4" aria-hidden="true" />
            <span>
              {translating
                ? t('translation.translatingButton')
                : translationResult
                  ? t('translation.loadButton')
                  : t('translation.translateButton')}
            </span>
          </Button>

          {translationResult && (
            <Button
              variant="secondary"
              onClick={() => handleTranslate(true)}
              disabled={translating || !hasTranscript}
              title={t('translation.refreshTitle')}
              aria-label={t('translation.refreshAria')}
            >
              <RefreshCw className={`h-4 w-4 ${translating ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('common.refresh')}</span>
            </Button>
          )}
        </div>
      </div>

      {!hasTranscript && (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-7 text-center">
          <p className="text-sm font-medium text-slate-200">
            {t('translation.noTranscriptTitle')}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('translation.noTranscriptBody')}
          </p>
        </div>
      )}

      {progress && progress.status !== 'idle' && (
        <div
          role="status"
          aria-live="polite"
          className={`space-y-2.5 rounded-xl border px-4 py-3.5 text-xs ${
            progress.status === 'failed'
              ? 'border-rose-400/35 bg-rose-500/10 text-rose-100'
              : progress.status === 'completed'
                ? 'border-emerald-400/35 bg-emerald-500/10 text-emerald-100'
                : 'border-cyan-400/35 bg-indigo-950/50 text-slate-100'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold">
              {progress.status === 'completed' ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
              ) : progress.status === 'failed' ? (
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
              ) : (
                <RefreshCw className="h-4 w-4 shrink-0 animate-spin text-cyan-300" aria-hidden="true" />
              )}
              <span>
                {progress.status === 'completed'
                  ? t('translation.progressCompleted', {
                      language: progress.language_name || selectedLanguageMeta?.name || targetLanguage,
                      completed: progress.completed_chunks,
                      total: progress.total_chunks || progress.completed_chunks,
                    })
                  : progress.status === 'started' && !progress.total_chunks
                    ? t('translation.progressStarted', {
                        language: progress.language_name || selectedLanguageMeta?.name || targetLanguage,
                      })
                    : t('translation.progressChunks', {
                        language: progress.language_name || selectedLanguageMeta?.name || targetLanguage,
                        completed: progress.completed_chunks,
                        total: progress.total_chunks,
                        percent: Number(progress.percent || 0).toFixed(1),
                      })}
              </span>
            </div>

            {progress.total_chunks > 0 && progress.status !== 'completed' && (
              <span className="font-mono text-[11px] text-cyan-200">
                {t('translation.progressCurrentChunk', {
                  current: progress.current_chunk || 1,
                  total: progress.total_chunks,
                })}
                {progress.estimated_remaining_seconds != null &&
                  progress.estimated_remaining_seconds > 0 && (
                    <span className="ml-2 text-slate-300">
                      • {t('translation.progressEta', {
                        eta: formatEtaDuration(progress.estimated_remaining_seconds),
                      })}
                    </span>
                  )}
              </span>
            )}
          </div>

          <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
            <div
              className={`h-full rounded-full transition-all duration-300 ${
                progress.status === 'failed'
                  ? 'bg-rose-400'
                  : progress.status === 'completed'
                    ? 'bg-emerald-400'
                    : 'bg-gradient-to-r from-indigo-400 via-cyan-400 to-teal-300'
              }`}
              style={{
                width: `${Math.min(100, Math.max(progress.status === 'started' ? 8 : 0, Number(progress.percent || 0)))}%`,
              }}
            />
          </div>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{error}</span>
          </div>
          {!translating && (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => handleTranslate(false, true)}
              className="shrink-0"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('translation.retryFailedButton')}</span>
            </Button>
          )}
        </div>
      )}

      {hasTranscript && checkingCache && !translationResult && (
        <div className="space-y-2 rounded-xl border border-white/[0.08] bg-[#080E23]/60 p-4">
          <div className="mm-shimmer h-4 w-1/3 rounded" />
          <div className="mm-shimmer h-20 rounded" />
        </div>
      )}

      {hasTranscript && !checkingCache && !translationResult && !error && selectedLanguageMeta && (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-7 text-center">
          <p className="text-sm font-medium text-slate-200">
            {t('translation.readyToTranslateTitle', {
              name: selectedLanguageMeta.name,
              code: selectedLanguageMeta.code.toUpperCase(),
            })}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('translation.readyToTranslateBody')}
          </p>
        </div>
      )}

      {hasTranscript && translationResult && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#080E23]/70 px-3 py-2">
            <div className="inline-flex rounded-lg border border-white/10 bg-white/[0.04] p-0.5 text-xs font-medium">
              {[
                { key: 'split', labelKey: 'translation.viewModes.split', icon: Columns2 },
                { key: 'translated', labelKey: 'translation.viewModes.translated' },
                { key: 'original', labelKey: 'translation.viewModes.original' },
              ].map((tab) => {
                const active = viewMode === tab.key
                const Icon = tab.icon
                return (
                  <button
                    key={tab.key}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setViewMode(tab.key)}
                    className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-all ${
                      active
                        ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white shadow-sm'
                        : 'text-slate-400 hover:bg-white/[0.06] hover:text-white'
                    }`}
                  >
                    {Icon && <Icon className="h-3.5 w-3.5" aria-hidden="true" />}
                    <span>{t(tab.labelKey)}</span>
                  </button>
                )
              })}
            </div>

            <Button
              variant="ghost"
              size="sm"
              onClick={() => setExpandedText((prev) => !prev)}
            >
              {expandedText ? (
                <>
                  <Minimize2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t('translation.compactHeight')}</span>
                </>
              ) : (
                <>
                  <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t('translation.expandFullText')}</span>
                </>
              )}
            </Button>
          </div>

          <div
            className={`grid gap-4 ${
              viewMode === 'split' ? 'lg:grid-cols-2' : 'grid-cols-1'
            }`}
          >
            {viewMode !== 'translated' && (
              <div className="space-y-2.5 rounded-xl border border-white/[0.08] bg-[#070B1E]/80 p-4">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                      {t('translation.originalHeading')}
                    </h4>
                    {originalLanguageCode && (
                      <span className="text-[11px] text-slate-500">
                        {t('translation.sourceLabel', {
                          code: originalLanguageCode.toUpperCase(),
                        })}
                      </span>
                    )}
                  </div>
                  <CopyButton text={originalTranscript} label={t('translation.copyOriginal')} />
                </div>
                <div
                  className={`${
                    expandedText ? '' : 'max-h-72 overflow-y-auto'
                  } text-sm leading-relaxed text-slate-300`}
                >
                  <FormattedContent content={originalTranscript} size="sm" />
                </div>
              </div>
            )}

            {viewMode !== 'original' && (
              <div className="space-y-2.5 rounded-xl border border-cyan-400/25 bg-gradient-to-br from-indigo-500/10 to-cyan-500/10 p-4">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-cyan-300">
                      {t('translation.translatedHeading', {
                        name: translationResult.language_name,
                      })}
                    </h4>
                    <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                      <CheckCircle2 className="h-3 w-3 text-emerald-400" aria-hidden="true" />
                      {t('translation.codeLabel', {
                        code: translationResult.language_code.toUpperCase(),
                      })}
                    </span>
                  </div>
                  <CopyButton
                    text={translatedTranscript}
                    label={t('translation.copyTranslated')}
                  />
                </div>
                <div
                  className={`${
                    expandedText ? '' : 'max-h-72 overflow-y-auto'
                  } text-sm leading-relaxed text-slate-100`}
                >
                  <FormattedContent content={translatedTranscript} size="sm" />
                </div>
              </div>
            )}
          </div>

          {(translatedSummary ||
            translatedKeyPoints.length > 0 ||
            translatedActions.length > 0 ||
            translatedDecisions.length > 0 ||
            translatedFollowUps.length > 0) && (
            <div className="rounded-xl border border-white/[0.08] bg-[#080E23]/70 p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs font-semibold text-slate-200">
                  {t('translation.insightsAvailable', {
                    name: translationResult.language_name,
                  })}
                </p>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setShowTranslatedInsights((prev) => !prev)}
                >
                  {showTranslatedInsights
                    ? t('translation.hideInsights')
                    : t('translation.showInsights')}
                </Button>
              </div>

              {showTranslatedInsights && (
                <div className="mt-4 space-y-4 border-t border-white/[0.08] pt-4 text-sm text-slate-200">
                  {translatedSummary && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                        {t('translation.translatedSummary')}
                      </p>
                      <div className="mt-1.5 rounded-xl border border-white/[0.06] bg-[#060918]/75 p-3 text-xs leading-relaxed text-slate-200">
                        <FormattedContent content={translatedSummary} size="sm" />
                      </div>
                    </div>
                  )}

                  {translatedKeyPoints.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                        {t('translation.translatedKeyPoints')}
                      </p>
                      <ul className="mt-1.5 list-disc space-y-1 ps-5 text-xs text-slate-300">
                        {translatedKeyPoints.map((pt, i) => (
                          <li key={i} dir="auto">
                            <FormattedContent content={pt} inline size="sm" />
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {translatedDecisions.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                        {t('translation.translatedDecisions')}
                      </p>
                      <ul className="mt-1.5 list-disc space-y-1 ps-5 text-xs text-slate-300">
                        {translatedDecisions.map((dec, i) => (
                          <li key={dec.id || i} dir="auto">
                            <FormattedContent content={dec.decision} inline size="sm" />
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {translatedActions.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                        {t('translation.translatedActionItems')}
                      </p>
                      <ul className="mt-1.5 space-y-1.5 text-xs">
                        {translatedActions.map((item, i) => (
                          <li
                            key={item.id || i}
                            dir="auto"
                            className="rounded-lg border border-white/[0.06] bg-[#060918]/70 px-3 py-2 text-slate-200"
                          >
                            <span className="font-medium text-white">
                              <FormattedContent content={item.task} inline size="sm" />
                            </span>
                            {item.assigned_to && ` — ${item.assigned_to}`}
                            {item.deadline && ` (${item.deadline})`}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {translatedFollowUps.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                        {t('translation.translatedFollowUps')}
                      </p>
                      <ul className="mt-1.5 list-disc space-y-1 ps-5 text-xs text-slate-300">
                        {translatedFollowUps.map((fu, i) => (
                          <li key={fu.id || i} dir="auto">
                            <FormattedContent content={fu.description} inline size="sm" />
                            {fu.follow_up_date ? ` (${fu.follow_up_date})` : ''}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
