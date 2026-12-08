import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Database,
  Globe,
  RefreshCw,
  Sparkles,
  Volume2,
} from 'lucide-react'
import { useLanguage } from '../../context/LanguageContext'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { ttsService } from '../../services/ttsService'
import { parseApiError } from '../../utils/errorUtils'
import { formatFileSize } from '../../utils/audioValidation'
import { formatDurationSeconds } from '../../utils/meetingUtils'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { StatusBadge } from '../common/StatusBadge'
import { AudioPlayer } from '../audio/AudioPlayer'

const SOURCE_MODES = [
  {
    key: 'original_transcript',
    labelKey: 'tts.sourceModes.original_transcript',
    contentType: 'transcript',
  },
  {
    key: 'translated_transcript',
    labelKey: 'tts.sourceModes.translated_transcript',
    contentType: 'transcript',
  },
  {
    key: 'summary',
    labelKey: 'tts.sourceModes.summary',
    contentType: 'summary',
  },
]

const AUDIO_FORMAT_OPTIONS = [
  { value: 'mp3', labelKey: 'tts.formatOptions.mp3' },
  { value: 'wav', labelKey: 'tts.formatOptions.wav' },
]

export function MeetingTtsSection({
  meetingId,
  originalTranscript = '',
  originalSummary = '',
  originalLanguageCode = 'en',
}) {
  const { preferredLanguage, uiLanguage, t } = useLanguage()

  const [ttsConfig, setTtsConfig] = useState(null)
  const [savedAudioRecords, setSavedAudioRecords] = useState([])
  const [loadingConfig, setLoadingConfig] = useState(true)
  const [configError, setConfigError] = useState('')

  const [sourceMode, setSourceMode] = useState('summary')
  const [selectedLanguage, setSelectedLanguage] = useState('')
  const [selectedVoice, setSelectedVoice] = useState('')
  const [audioFormat, setAudioFormat] = useState('mp3')

  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [generatedRecord, setGeneratedRecord] = useState(null)
  const [audioBlobUrl, setAudioBlobUrl] = useState(null)
  const [fetchingAudio, setFetchingAudio] = useState(false)

  const blobUrlRef = useRef(null)

  const revokeCurrentBlob = useCallback(() => {
    if (blobUrlRef.current) {
      URL.revokeObjectURL(blobUrlRef.current)
      blobUrlRef.current = null
    }
    setAudioBlobUrl(null)
  }, [])

  useEffect(() => {
    return () => {
      if (blobUrlRef.current) {
        URL.revokeObjectURL(blobUrlRef.current)
        blobUrlRef.current = null
      }
    }
  }, [])

  const loadTtsConfig = useCallback(async () => {
    setLoadingConfig(true)
    setConfigError('')
    try {
      const [langData, listData] = await Promise.all([
        ttsService.listTtsLanguages(),
        meetingId ? ttsService.listMeetingTts(meetingId) : Promise.resolve({ audio_files: [] }),
      ])
      setTtsConfig(langData)
      setSavedAudioRecords(listData?.audio_files || [])
    } catch (err) {
      setConfigError(parseApiError(err, 'tts.loadConfigError').message)
    } finally {
      setLoadingConfig(false)
    }
  }, [meetingId])

  useEffect(() => {
    loadTtsConfig()
  }, [loadTtsConfig])

  const supportedLanguages = useMemo(
    () => ttsConfig?.supported || [],
    [ttsConfig]
  )

  const normalizedOriginalLang = (originalLanguageCode || 'en').trim().toLowerCase()
  const isOriginalLangSupportedForTts = useMemo(
    () => supportedLanguages.some((item) => item.code === normalizedOriginalLang),
    [supportedLanguages, normalizedOriginalLang]
  )

  // Keep selectedLanguage aligned cleanly with sourceMode and backend-supported TTS languages
  useEffect(() => {
    if (supportedLanguages.length === 0) return

    if (sourceMode === 'original_transcript') {
      setSelectedLanguage(isOriginalLangSupportedForTts ? normalizedOriginalLang : '')
      return
    }

    setSelectedLanguage((prev) => {
      if (prev && supportedLanguages.some((item) => item.code === prev)) {
        return prev
      }
      if (preferredLanguage && supportedLanguages.some((item) => item.code === preferredLanguage)) {
        return preferredLanguage
      }
      return supportedLanguages[0]?.code || ''
    })
  }, [sourceMode, normalizedOriginalLang, isOriginalLangSupportedForTts, preferredLanguage, supportedLanguages])

  const selectedLangEntry = useMemo(
    () => supportedLanguages.find((item) => item.code === selectedLanguage) || null,
    [supportedLanguages, selectedLanguage]
  )

  const isSelectedLanguageSupported = Boolean(selectedLangEntry)
  const availableVoices = useMemo(
    () => selectedLangEntry?.voices || [],
    [selectedLangEntry]
  )

  // Keep selectedVoice synchronized with available voices for the active language
  useEffect(() => {
    if (!isSelectedLanguageSupported || availableVoices.length === 0) {
      setSelectedVoice('')
      return
    }
    setSelectedVoice((prev) =>
      prev && availableVoices.includes(prev)
        ? prev
        : selectedLangEntry.default_voice || availableVoices[0]
    )
  }, [isSelectedLanguageSupported, availableVoices, selectedLangEntry])

  const hasTranscript = Boolean(originalTranscript && originalTranscript.trim())
  const hasSummary = Boolean(originalSummary && originalSummary.trim())

  const selectedSourceConfig =
    SOURCE_MODES.find((m) => m.key === sourceMode) || SOURCE_MODES[0]
  const isSelectedContentAvailable =
    sourceMode === 'summary' ? hasSummary : hasTranscript

  const matchingSavedRecord = useMemo(
    () =>
      savedAudioRecords.find(
        (rec) =>
          rec.status === 'completed' &&
          rec.content_type === selectedSourceConfig.contentType &&
          rec.language_code === selectedLanguage &&
          rec.voice_name === selectedVoice &&
          rec.audio_format === audioFormat
      ) || null,
    [savedAudioRecords, selectedSourceConfig.contentType, selectedLanguage, selectedVoice, audioFormat]
  )

  const handleLoadCachedAudio = async () => {
    if (!matchingSavedRecord || generating || fetchingAudio) return
    setError('')
    setFetchingAudio(true)
    try {
      const audioBlob = await ttsService.fetchTtsAudioBlob(matchingSavedRecord.id)
      revokeCurrentBlob()
      const nextUrl = URL.createObjectURL(audioBlob)
      blobUrlRef.current = nextUrl
      setGeneratedRecord({ ...matchingSavedRecord, cached: true })
      setAudioBlobUrl(nextUrl)
    } catch (err) {
      setError(parseApiError(err, 'tts.loadCachedError').message)
    } finally {
      setFetchingAudio(false)
    }
  }

  const handleGenerateSpeech = async (forceRefresh = false) => {
    setError('')

    if (!isSelectedContentAvailable) {
      setError(
        sourceMode === 'summary'
          ? t('tts.noSummaryError')
          : t('tts.noTranscriptError')
      )
      return
    }

    if (!selectedLanguage) {
      setError(t('tts.selectLanguageError'))
      return
    }

    if (!isSelectedLanguageSupported) {
      setError(
        t('tts.unsupportedError', {
          provider: ttsConfig?.provider || 'edge-tts',
          name: selectedLangEntry?.name || selectedLanguage.toUpperCase(),
          code: selectedLanguage,
        })
      )
      return
    }

    if (!selectedVoice) {
      setError(t('tts.noVoiceError'))
      return
    }

    revokeCurrentBlob()
    setGenerating(true)
    try {
      const record = await ttsService.generateMeetingTts(meetingId, {
        content_type: selectedSourceConfig.contentType,
        target_language: selectedLanguage,
        voice_name: selectedVoice,
        audio_format: audioFormat,
        force_refresh: forceRefresh,
      })

      setGeneratedRecord(record)
      setSavedAudioRecords((prev) => {
        const filtered = prev.filter((item) => item.id !== record.id)
        return [record, ...filtered]
      })

      if (record?.status === 'completed' && record?.id) {
        setFetchingAudio(true)
        try {
          const audioBlob = await ttsService.fetchTtsAudioBlob(record.id)
          revokeCurrentBlob()
          const nextUrl = URL.createObjectURL(audioBlob)
          blobUrlRef.current = nextUrl
          setAudioBlobUrl(nextUrl)
        } finally {
          setFetchingAudio(false)
        }
      }
    } catch (err) {
      setError(parseApiError(err, 'tts.generateError').message)
    } finally {
      setGenerating(false)
    }
  }

  return (
    <Card className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-cyan-400/30 bg-gradient-to-br from-indigo-500/20 to-cyan-500/20 text-cyan-300">
            <Volume2 className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h3 className="font-display text-base font-semibold text-white">
              {t('tts.title')}
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              {ttsConfig?.provider
                ? t('tts.subtitleWithProvider', { provider: ttsConfig.provider })
                : t('tts.subtitle')}
            </p>
          </div>
        </div>

        {ttsConfig && (
          <StatusBadge tone="blue">
            {t('tts.languageCountBadge', {
              count: formatLocalizedNumber(supportedLanguages.length, uiLanguage),
            })}
          </StatusBadge>
        )}
      </div>

      {configError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-2.5 text-xs font-medium text-rose-200"
        >
          <span>{configError}</span>
          <Button variant="secondary" size="sm" onClick={loadTtsConfig}>
            {t('common.retry')}
          </Button>
        </div>
      )}

      {/* Source Content Mode Tabs */}
      <div className="space-y-2">
        <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
          {t('tts.stepContent')}
        </label>
        <div className="grid gap-2.5 sm:grid-cols-3">
          {SOURCE_MODES.map((mode) => {
            const active = sourceMode === mode.key
            const available = mode.key === 'summary' ? hasSummary : hasTranscript
            return (
              <button
                key={mode.key}
                type="button"
                disabled={generating}
                onClick={() => {
                  if (mode.key !== sourceMode) {
                    revokeCurrentBlob()
                    setGeneratedRecord(null)
                  }
                  setSourceMode(mode.key)
                  setError('')
                }}
                aria-pressed={active}
                className={`flex flex-col items-start rounded-xl border px-3.5 py-3 text-start transition-all ${
                  active
                    ? 'border-cyan-400/45 bg-gradient-to-br from-indigo-500/20 to-cyan-500/15 text-white shadow-sm shadow-cyan-500/15'
                    : 'border-white/[0.08] bg-white/[0.03] text-slate-300 hover:border-white/20 hover:bg-white/[0.06]'
                } disabled:opacity-60`}
              >
                <span className="text-xs font-semibold">{t(mode.labelKey)}</span>
                <span className="mt-0.5 text-[11px] text-slate-400">
                  {available ? t('tts.contentReady') : t('tts.unavailable')}
                </span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Language, Voice & Audio Format Controls */}
      <div className="grid gap-4 rounded-xl border border-white/[0.08] bg-[#080E23]/75 p-4 sm:grid-cols-3">
        <div className="space-y-1.5">
          <label
            htmlFor="tts-language-select"
            className="block text-xs font-semibold text-slate-300"
          >
            {t('tts.speechLanguageLabel')}
          </label>
          <div className="relative">
            <Globe
              className="pointer-events-none absolute start-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-cyan-400"
              aria-hidden="true"
            />
            <select
              id="tts-language-select"
              value={selectedLanguage}
              disabled={
                loadingConfig ||
                generating ||
                sourceMode === 'original_transcript' ||
                supportedLanguages.length === 0
              }
              onChange={(e) => {
                revokeCurrentBlob()
                setGeneratedRecord(null)
                setSelectedLanguage(e.target.value)
                setError('')
              }}
              className="h-10 w-full rounded-xl border border-white/12 bg-[#0B1228] ps-9 pe-3 text-xs font-medium text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-55"
            >
              {supportedLanguages.length === 0 ? (
                <option value="" className="bg-[#0B1228] text-slate-100">
                  {loadingConfig ? t('tts.loadingLanguages') : t('tts.noLanguages')}
                </option>
              ) : (
                supportedLanguages.map((lang) => (
                  <option key={lang.code} value={lang.code} className="bg-[#0B1228] text-slate-100">
                    {lang.name} ({lang.code.toUpperCase()})
                  </option>
                ))
              )}
            </select>
          </div>
          {sourceMode === 'original_transcript' && (
            <p className="text-[11px] text-slate-400">
              {t('tts.lockedToOriginal', { code: normalizedOriginalLang.toUpperCase() })}
            </p>
          )}
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="tts-voice-select"
            className="block text-xs font-semibold text-slate-300"
          >
            {t('tts.voiceLabel')}
          </label>
          <select
            id="tts-voice-select"
            value={selectedVoice}
            disabled={loadingConfig || generating || !isSelectedLanguageSupported || availableVoices.length === 0}
            onChange={(e) => {
              setSelectedVoice(e.target.value)
              setError('')
            }}
            className="h-10 w-full rounded-xl border border-white/12 bg-[#0B1228] px-3 text-xs font-medium text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-55"
          >
            {!isSelectedLanguageSupported || availableVoices.length === 0 ? (
              <option value="" className="bg-[#0B1228] text-slate-100">{t('tts.noVoice')}</option>
            ) : (
              availableVoices.map((voice) => (
                <option key={voice} value={voice} className="bg-[#0B1228] text-slate-100">
                  {voice}
                  {voice === selectedLangEntry?.default_voice ? t('tts.defaultSuffix') : ''}
                </option>
              ))
            )}
          </select>
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="tts-format-select"
            className="block text-xs font-semibold text-slate-300"
          >
            {t('tts.audioFormatLabel')}
          </label>
          <select
            id="tts-format-select"
            value={audioFormat}
            disabled={generating}
            onChange={(e) => setAudioFormat(e.target.value)}
            className="h-10 w-full rounded-xl border border-white/12 bg-[#0B1228] px-3 text-xs font-medium text-slate-100 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-55"
          >
            {AUDIO_FORMAT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value} className="bg-[#0B1228] text-slate-100">
                {t(opt.labelKey)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {!loadingConfig &&
        sourceMode === 'original_transcript' &&
        supportedLanguages.length > 0 &&
        !isOriginalLangSupportedForTts && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-xl border border-amber-400/35 bg-amber-500/12 px-3.5 py-3 text-xs font-medium text-amber-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
            <span>
              {t('tts.unsupportedBanner', {
                provider: ttsConfig?.provider || 'edge-tts',
                name: normalizedOriginalLang.toUpperCase(),
                code: normalizedOriginalLang,
              })}
            </span>
          </div>
        )}

      {!isSelectedContentAvailable && (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-5 text-center text-xs text-slate-400">
          {sourceMode === 'summary' ? t('tts.noSummaryText') : t('tts.noTranscriptText')}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-400">
          {matchingSavedRecord ? (
            <span className="inline-flex items-center gap-1.5 font-medium text-emerald-300">
              <Database className="h-3.5 w-3.5" aria-hidden="true" />
              {t('tts.cachedExists', { id: matchingSavedRecord.id })}
            </span>
          ) : (
            t('tts.cacheNote')
          )}
        </p>

        <div className="flex flex-wrap items-center gap-2">
          {matchingSavedRecord && (!audioBlobUrl || generatedRecord?.id !== matchingSavedRecord.id) && (
            <Button
              variant="secondary"
              loading={fetchingAudio}
              disabled={loadingConfig || generating || fetchingAudio}
              onClick={handleLoadCachedAudio}
            >
              <Database className="h-4 w-4 text-emerald-300" aria-hidden="true" />
              <span>{t('tts.playCached')}</span>
            </Button>
          )}

          <Button
            onClick={() => handleGenerateSpeech(false)}
            loading={generating || fetchingAudio}
            disabled={
              loadingConfig ||
              generating ||
              fetchingAudio ||
              !isSelectedContentAvailable ||
              !isSelectedLanguageSupported ||
              !selectedVoice
            }
          >
            <Volume2 className="h-4 w-4" aria-hidden="true" />
            <span>
              {generating
                ? t('tts.generating')
                : fetchingAudio
                  ? t('tts.loadingAudio')
                  : t('tts.generateSpeech')}
            </span>
          </Button>

          {generatedRecord && (
            <Button
              variant="secondary"
              disabled={generating || fetchingAudio || !isSelectedContentAvailable || !isSelectedLanguageSupported}
              onClick={() => handleGenerateSpeech(true)}
              title={t('tts.regenerateTitle')}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              <span>{t('tts.regenerate')}</span>
            </Button>
          )}
        </div>
      </div>

      {generatedRecord && (
        <div className="mm-scale-in space-y-3.5 rounded-2xl border border-emerald-400/25 bg-gradient-to-br from-emerald-500/10 via-indigo-500/8 to-cyan-500/10 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
              <span className="font-display text-sm font-semibold text-white">
                {t('tts.speechGenerated', { type: generatedRecord.content_type })}
              </span>
              <StatusBadge tone={generatedRecord.cached ? 'green' : 'blue'}>
                {generatedRecord.cached ? (
                  <span className="inline-flex items-center gap-1">
                    <Database className="h-3 w-3" aria-hidden="true" />
                    {t('tts.cachedReused')}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1">
                    <Sparkles className="h-3 w-3" aria-hidden="true" />
                    {t('tts.newlySynthesized')}
                  </span>
                )}
              </StatusBadge>
            </div>

            <span className="font-mono text-xs font-medium text-slate-400">
              {t('common.audioNumber', { id: generatedRecord.id })}
            </span>
          </div>

          <div className="grid gap-2 text-xs text-slate-300 sm:grid-cols-4">
            <div>
              <span className="text-slate-400">{t('tts.voice')} </span>
              <strong className="text-white">{generatedRecord.voice_name}</strong>
            </div>
            <div>
              <span className="text-slate-400">{t('tts.language')} </span>
              <strong className="text-cyan-200">
                {generatedRecord.language_code.toUpperCase()}
              </strong>
            </div>
            <div>
              <span className="text-slate-400">{t('tts.duration')} </span>
              <strong className="text-white">
                {formatDurationSeconds(generatedRecord.duration_seconds, t, uiLanguage) || t('tts.ready')}
              </strong>
            </div>
            <div>
              <span className="text-slate-400">{t('tts.size')} </span>
              <strong className="font-mono text-white">
                {formatFileSize(generatedRecord.size_bytes, uiLanguage)} ({generatedRecord.audio_format.toUpperCase()})
              </strong>
            </div>
          </div>

          {audioBlobUrl && (
            <AudioPlayer
              src={audioBlobUrl}
              title={`${t(selectedSourceConfig.labelKey)} • ${generatedRecord.language_code.toUpperCase()}`}
              subtitle={`${generatedRecord.voice_name} • ${generatedRecord.audio_format.toUpperCase()}`}
              fallbackDuration={generatedRecord.duration_seconds || 0}
            />
          )}
        </div>
      )}
    </Card>
  )
}
