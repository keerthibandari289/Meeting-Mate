import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Globe,
  Mic,
  Type,
  Upload,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { AudioDropzone } from '../components/audio/AudioDropzone'
import { UploadProgressPanel } from '../components/audio/UploadProgressPanel'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { InputField } from '../components/common/InputField'
import { StatusBadge } from '../components/common/StatusBadge'
import { ProcessingStatusCard } from '../components/meetings/ProcessingStatusCard'
import { useLanguage } from '../context/LanguageContext'
import { useAuth } from '../hooks/useAuth'
import { useProcessingStatus } from '../hooks/useProcessingStatus'
import { meetingService } from '../services/meetingService'
import { uploadService } from '../services/uploadService'
import {
  formatFileSize,
  stripAudioExtension,
  validateAudioFile,
} from '../utils/audioValidation'
import { parseApiError } from '../utils/errorUtils'
import { getMeetingStatusMeta, getProcessingStageLabel } from '../utils/meetingUtils'

function formatDateTimeForBackend(localDateTime) {
  if (!localDateTime) return undefined
  // Input type="datetime-local" yields YYYY-MM-DDTHH:mm
  const normalized = localDateTime.replace('T', ' ').trim()
  return normalized.length === 16 ? `${normalized}:00` : normalized
}

export default function UploadMeeting() {
  const navigate = useNavigate()
  const { isAuthenticated } = useAuth()
  const { languages, preferredLanguage, uiLanguage, t } = useLanguage()

  const [selectedFile, setSelectedFile] = useState(null)
  const [selectedFormat, setSelectedFormat] = useState(null)
  const [validatingFile, setValidatingFile] = useState(false)

  const [title, setTitle] = useState('')
  const [targetLanguage, setTargetLanguage] = useState(preferredLanguage || 'en')
  const [meetingDate, setMeetingDate] = useState('')

  const [phase, setPhase] = useState('idle') // idle | uploading | queueing | success
  const [progress, setProgress] = useState({ percentage: 0, loadedBytes: 0, totalBytes: 0 })
  const [errorMessage, setErrorMessage] = useState('')
  const [uploadedInfo, setUploadedInfo] = useState(null)
  const [createdJob, setCreatedJob] = useState(null)

  const abortControllerRef = useRef(null)
  const isSubmittingRef = useRef(false)
  const uploadedFileCacheRef = useRef(null)

  useEffect(() => {
    if (preferredLanguage && phase === 'idle') {
      setTargetLanguage(preferredLanguage)
    }
  }, [preferredLanguage, phase])

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort()
    }
  }, [])

  const isBusy = phase === 'uploading' || phase === 'queueing'

  const handleSelectFile = async (candidateFile) => {
    if (isBusy) return
    if (!isAuthenticated) {
      setErrorMessage(t('upload.loginRequired'))
      return
    }
    setErrorMessage('')
    setCreatedJob(null)
    setUploadedInfo(null)
    uploadedFileCacheRef.current = null
    setPhase('idle')
    setProgress({ percentage: 0, loadedBytes: 0, totalBytes: 0 })

    setValidatingFile(true)
    const validation = await validateAudioFile(candidateFile, t, uiLanguage)
    setValidatingFile(false)

    if (!validation.valid) {
      setSelectedFile(null)
      setSelectedFormat(null)
      setErrorMessage(validation.error)
      return
    }

    setSelectedFile(candidateFile)
    setSelectedFormat(validation.format)
    setTitle((prev) => (prev.trim() ? prev : stripAudioExtension(candidateFile.name)))
  }

  const handleRemoveFile = () => {
    if (isBusy) return
    setSelectedFile(null)
    setSelectedFormat(null)
    setUploadedInfo(null)
    setCreatedJob(null)
    uploadedFileCacheRef.current = null
    setErrorMessage('')
    setPhase('idle')
    setProgress({ percentage: 0, loadedBytes: 0, totalBytes: 0 })
  }

  const handleCancelUpload = () => {
    abortControllerRef.current?.abort()
  }

  const handleReset = () => {
    setSelectedFile(null)
    setSelectedFormat(null)
    setTitle('')
    setMeetingDate('')
    setTargetLanguage(preferredLanguage || 'en')
    setUploadedInfo(null)
    setCreatedJob(null)
    uploadedFileCacheRef.current = null
    setErrorMessage('')
    setPhase('idle')
    setProgress({ percentage: 0, loadedBytes: 0, totalBytes: 0 })
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (isSubmittingRef.current || isBusy) return
    if (!isAuthenticated) {
      setErrorMessage(t('upload.loginRequired'))
      return
    }

    setErrorMessage('')
    if (!selectedFile) {
      setErrorMessage(t('upload.selectAudioError'))
      return
    }
    const cleanTitle = title.trim()
    if (!cleanTitle) {
      setErrorMessage(t('upload.enterTitleError'))
      return
    }

    const fileSignatureKey = `${selectedFile.name}:${selectedFile.size}:${selectedFile.lastModified}`
    const controller = new AbortController()
    abortControllerRef.current = controller
    isSubmittingRef.current = true

    try {
      let uploadResponse =
        uploadedFileCacheRef.current?.key === fileSignatureKey
          ? uploadedFileCacheRef.current.response
          : null

      if (!uploadResponse) {
        setPhase('uploading')
        setProgress({
          percentage: 0,
          loadedBytes: 0,
          totalBytes: selectedFile.size,
        })

        uploadResponse = await uploadService.uploadAudio(selectedFile, {
          signal: controller.signal,
          onUploadProgress: (progressEvent) => {
            const total = progressEvent.total || selectedFile.size || 0
            const loaded = progressEvent.loaded || 0
            const pct = total > 0 ? Math.min(100, Math.round((loaded / total) * 100)) : 0
            setProgress({
              percentage: pct,
              loadedBytes: loaded,
              totalBytes: total,
            })
          },
        })

        uploadedFileCacheRef.current = {
          key: fileSignatureKey,
          response: uploadResponse,
        }
        setUploadedInfo(uploadResponse)
        setProgress({
          percentage: 100,
          loadedBytes: selectedFile.size,
          totalBytes: selectedFile.size,
        })
      }

      setPhase('queueing')
      const jobStatus = await meetingService.processUploadedMeetingAsync({
        uploadId: uploadResponse.upload_id,
        title: cleanTitle,
        targetLanguage,
        meetingDate: formatDateTimeForBackend(meetingDate),
      })

      setCreatedJob(jobStatus)
      setPhase('success')
    } catch (error) {
      const parsed = parseApiError(error, 'upload.uploadFailedError')
      setPhase('idle')
      setErrorMessage(parsed.message)
    } finally {
      abortControllerRef.current = null
      isSubmittingRef.current = false
    }
  }

  const {
    statusData: liveStatus,
    polling: isPollingStatus,
    error: pollError,
    retryPolling,
  } = useProcessingStatus({
    meetingId: createdJob?.meeting_id,
    initialStatus: createdJob,
    enabled: phase === 'success' && Boolean(createdJob?.meeting_id),
    intervalMs: 2500,
  })

  const effectiveJobStatus = liveStatus || createdJob
  const effectiveMeetingStatus = effectiveJobStatus?.meeting_status || effectiveJobStatus?.status
  const jobMeetingStatusMeta = getMeetingStatusMeta(effectiveMeetingStatus, t)

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 className="font-display text-2xl font-bold tracking-tight text-white">
            {t('upload.title')}
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            {t('upload.subtitle')}
          </p>
        </div>

        <Link
          to="/meetings"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-cyan-300 transition-colors hover:text-cyan-200"
        >
          <span>{t('upload.viewAllMeetings')}</span>
          <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden="true" />
        </Link>
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="mm-scale-in flex items-start gap-2.5 rounded-2xl border border-rose-400/35 bg-rose-500/12 px-4 py-3.5 text-sm text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}

      {phase === 'success' && effectiveJobStatus ? (
        <div className="space-y-4">
          <Card
            className={
              effectiveMeetingStatus === 'failed'
                ? 'border-rose-400/35 bg-gradient-to-br from-rose-500/12 to-transparent'
                : 'border-emerald-400/35 bg-gradient-to-br from-emerald-500/12 to-transparent'
            }
          >
            <div className="flex flex-col gap-5">
              <div className="flex items-start gap-3.5">
                <div
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border ${
                    effectiveMeetingStatus === 'failed'
                      ? 'border-rose-400/30 bg-rose-500/20 text-rose-300'
                      : 'border-emerald-400/30 bg-emerald-500/20 text-emerald-300'
                  }`}
                >
                  {effectiveMeetingStatus === 'failed' ? (
                    <AlertCircle className="h-6 w-6" aria-hidden="true" />
                  ) : (
                    <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
                  )}
                </div>
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge tone="green">{t('upload.success.uploadComplete')}</StatusBadge>
                    <StatusBadge tone={jobMeetingStatusMeta.tone} dot>
                      {jobMeetingStatusMeta.label}
                    </StatusBadge>
                  </div>
                  <h3 className="font-display text-lg font-bold text-white">
                    {effectiveMeetingStatus === 'completed'
                      ? t('upload.success.readyTitle', { id: effectiveJobStatus.meeting_id })
                      : effectiveMeetingStatus === 'failed'
                        ? t('upload.success.failedTitle', { id: effectiveJobStatus.meeting_id })
                        : t('upload.success.processingTitle', {
                            id: effectiveJobStatus.meeting_id,
                          })}
                  </h3>
                  <p className="text-sm text-slate-300">
                    {effectiveMeetingStatus === 'completed'
                      ? t('upload.success.readyBody')
                      : effectiveMeetingStatus === 'failed'
                        ? t('upload.success.failedBody')
                        : t('upload.success.processingBody')}
                  </p>
                </div>
              </div>

              <div className="grid gap-3 rounded-xl border border-white/[0.08] bg-[#070B1E]/70 p-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <p className="font-medium text-slate-400">{t('upload.success.meetingId')}</p>
                  <p className="mt-0.5 font-mono font-semibold text-white">
                    #{effectiveJobStatus.meeting_id}
                  </p>
                </div>
                <div>
                  <p className="font-medium text-slate-400">{t('upload.success.backendStatus')}</p>
                  <p className="mt-0.5 font-semibold text-white">
                    {jobMeetingStatusMeta.label} (
                    {getProcessingStageLabel(effectiveJobStatus.stage, t)})
                  </p>
                </div>
                <div>
                  <p className="font-medium text-slate-400">{t('upload.success.audioFormat')}</p>
                  <p className="mt-0.5 font-semibold text-cyan-200">
                    {uploadedInfo?.format ||
                      effectiveJobStatus.audio_format ||
                      t('upload.success.audioFallback')}
                  </p>
                </div>
                <div>
                  <p className="font-medium text-slate-400">{t('upload.success.fileSize')}</p>
                  <p className="mt-0.5 font-mono font-semibold text-white">
                    {uploadedInfo?.size_bytes
                      ? formatFileSize(uploadedInfo.size_bytes, uiLanguage)
                      : t('upload.success.saved')}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <Button onClick={() => navigate(`/meetings/${effectiveJobStatus.meeting_id}`)}>
                  <span>
                    {effectiveMeetingStatus === 'completed'
                      ? t('upload.success.viewResults')
                      : t('upload.success.openDetails')}
                  </span>
                  <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
                </Button>
                <Link
                  to="/meetings"
                  className="inline-flex h-10 items-center rounded-xl border border-white/12 bg-white/[0.06] px-4 text-sm font-semibold text-slate-200 transition-colors hover:bg-white/[0.11] hover:text-white"
                >
                  {t('upload.success.viewLibrary')}
                </Link>
                <Button variant="ghost" onClick={handleReset}>
                  {t('upload.success.uploadAnother')}
                </Button>
              </div>
            </div>
          </Card>

          <ProcessingStatusCard
            statusData={effectiveJobStatus}
            polling={isPollingStatus}
            pollError={pollError}
            onRetry={retryPolling}
          />
        </div>
      ) : (
        <Card variant="featured">
          <form onSubmit={handleSubmit} noValidate className="space-y-6">
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="audio-upload-file"
                  className="block text-sm font-semibold text-white"
                >
                  {t('upload.stepAudio')}
                </label>
                <span className="rounded-full border border-white/10 bg-white/[0.05] px-2.5 py-0.5 text-xs text-slate-300">
                  {t('upload.maxSizeBadge')}
                </span>
              </div>

              <AudioDropzone
                file={selectedFile}
                fileFormat={selectedFormat}
                disabled={isBusy}
                validating={validatingFile}
                onSelectFile={handleSelectFile}
                onRemoveFile={handleRemoveFile}
              />
            </div>

            <div className="space-y-4 border-t border-white/[0.08] pt-5">
              <p className="text-sm font-semibold text-white">{t('upload.stepDetails')}</p>

              <InputField
                id="upload-meeting-title"
                label={t('upload.titleLabel')}
                type="text"
                icon={Type}
                placeholder={t('upload.titlePlaceholder')}
                value={title}
                disabled={isBusy}
                onChange={(e) => setTitle(e.target.value)}
                required
              />

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label
                    htmlFor="upload-target-language"
                    className="block text-xs font-semibold uppercase tracking-wide text-slate-300"
                  >
                    {t('upload.outputLanguageLabel')}
                  </label>
                  <div className="relative">
                    <Globe
                      className="pointer-events-none absolute start-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-cyan-400"
                      aria-hidden="true"
                    />
                    <select
                      id="upload-target-language"
                      name="target_language"
                      value={targetLanguage}
                      disabled={isBusy}
                      onChange={(e) => setTargetLanguage(e.target.value)}
                      className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 py-2.5 ps-10 pe-3.5 text-sm text-slate-100 transition-colors hover:border-white/25 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-60"
                    >
                      {languages.length === 0 ? (
                        <option value={targetLanguage} className="bg-[#0B1228] text-slate-100">
                          {targetLanguage.toUpperCase()}
                        </option>
                      ) : (
                        languages.map((lang) => (
                          <option key={lang.code} value={lang.code} className="bg-[#0B1228] text-slate-100">
                            {lang.name}
                          </option>
                        ))
                      )}
                    </select>
                  </div>
                </div>

                <InputField
                  id="upload-meeting-date"
                  label={t('upload.dateTimeLabel')}
                  type="datetime-local"
                  icon={Calendar}
                  value={meetingDate}
                  disabled={isBusy}
                  onChange={(e) => setMeetingDate(e.target.value)}
                />
              </div>
            </div>

            {isBusy && (
              <UploadProgressPanel
                phase={phase}
                percentage={progress.percentage}
                loadedBytes={progress.loadedBytes}
                totalBytes={progress.totalBytes}
                canCancel={phase === 'uploading'}
                onCancel={handleCancelUpload}
              />
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.08] pt-5">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Mic className="h-4 w-4 shrink-0 text-cyan-400" aria-hidden="true" />
                <span>{t('upload.jwtBadge')}</span>
              </div>

              <div className="flex items-center gap-2.5">
                {selectedFile && !isBusy && (
                  <Button variant="secondary" onClick={handleRemoveFile}>
                    {t('common.clearSelection')}
                  </Button>
                )}
                <Button
                  type="submit"
                  loading={isBusy}
                  disabled={!selectedFile || validatingFile || isBusy}
                >
                  <Upload className="h-4 w-4" aria-hidden="true" />
                  <span>{isBusy ? t('upload.submitting') : t('upload.submit')}</span>
                </Button>
              </div>
            </div>
          </form>
        </Card>
      )}
    </div>
  )
}
