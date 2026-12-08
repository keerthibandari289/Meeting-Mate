import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  FileText,
  Globe,
  ListChecks,
  MessageSquareText,
  RefreshCw,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { ConfirmDialog } from '../components/common/ConfirmDialog'
import { StatusBadge } from '../components/common/StatusBadge'
import { ActionItemsSection } from '../components/meetings/ActionItemsSection'
import { CopyButton } from '../components/meetings/CopyButton'
import { DownloadSummaryPdfButton } from '../components/meetings/DownloadSummaryPdfButton'
import { MeetingDecisionsSection } from '../components/meetings/MeetingDecisionsSection'
import { MeetingTranslationSection } from '../components/meetings/MeetingTranslationSection'
import { MeetingTtsSection } from '../components/meetings/MeetingTtsSection'
import { ProcessingStatusCard } from '../components/meetings/ProcessingStatusCard'
import { useLanguage } from '../context/LanguageContext'
import { useProcessingStatus } from '../hooks/useProcessingStatus'
import { formatLocalizedNumber } from '../i18n/formatters'
import { meetingService } from '../services/meetingService'
import { parseApiError } from '../utils/errorUtils'
import {
  formatDurationSeconds,
  formatMeetingDate,
  getMeetingStatusMeta,
  parseStructuredSummary,
  resolveLanguageName,
} from '../utils/meetingUtils'

export default function MeetingDetails() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { languages, uiLanguage, t } = useLanguage()

  const [details, setDetails] = useState(null)
  const [processingStatus, setProcessingStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [transcriptExpanded, setTranscriptExpanded] = useState(false)
  const [showFullSummary, setShowFullSummary] = useState(false)
  const [pdfNotice, setPdfNotice] = useState('')
  const [pdfError, setPdfError] = useState('')

  const [confirmOpen, setConfirmOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  const loadMeeting = useCallback(async () => {
    setLoading(true)
    setError('')
    setProcessingStatus(null)
    try {
      const data = await meetingService.getMeeting(id)
      setDetails(data)

      try {
        const statusRes = await meetingService.getMeetingStatus(id)
        setProcessingStatus(statusRes)
      } catch {
        // Manually created meetings may not have a processing_jobs row
      }
    } catch (err) {
      setDetails(null)
      setError(parseApiError(err, 'meetingDetails.loadErrorFallback').message)
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    loadMeeting()
  }, [loadMeeting])

  const meeting = details?.meeting || null

  const {
    statusData: polledStatus,
    polling: statusPolling,
    error: statusPollError,
    retryPolling,
  } = useProcessingStatus({
    meetingId: meeting?.id,
    initialStatus: processingStatus,
    enabled: Boolean(meeting?.id && meeting?.status === 'processing'),
    intervalMs: 2500,
    onComplete: () => {
      loadMeeting()
    },
    onFailure: () => {
      loadMeeting()
    },
  })

  const effectiveStatusData = polledStatus || processingStatus
  const transcriptText = details?.transcript?.original_transcript || ''
  const summaryText = details?.summary?.original_summary || ''
  const parsedSummary = useMemo(() => parseStructuredSummary(summaryText), [summaryText])
  const keyPoints = parsedSummary.keyPoints
  const actionItems = details?.action_items || []
  const decisions = details?.decisions || []
  const followUps = details?.follow_ups || []

  const languageCode =
    details?.transcript?.language_code || details?.summary?.language_code || null
  const languageLabel = resolveLanguageName(languageCode, languages)
  const durationLabel = formatDurationSeconds(
    effectiveStatusData?.duration_seconds,
    t,
    uiLanguage
  )
  const statusMeta = getMeetingStatusMeta(
    effectiveStatusData?.meeting_status || meeting?.status,
    t
  )

  const transcriptIsLong = transcriptText.length > 700
  const displayedTranscript =
    !transcriptIsLong || transcriptExpanded
      ? transcriptText
      : `${transcriptText.slice(0, 700).trimEnd()}...`

  const handleDelete = async () => {
    if (!meeting) return
    setDeleting(true)
    setDeleteError('')
    try {
      await meetingService.deleteMeeting(meeting.id)
      navigate('/meetings', { replace: true })
    } catch (err) {
      setDeleteError(parseApiError(err, 'meetingDetails.deleteError').message)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/meetings"
          className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-3 py-1.5 text-sm font-semibold text-slate-300 transition-colors hover:border-cyan-400/40 hover:text-cyan-200"
        >
          <ArrowLeft className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
          <span>{t('meetingDetails.backToMeetings')}</span>
        </Link>

        {meeting && (
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={loadMeeting}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('common.refresh')}</span>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setDeleteError('')
                setConfirmOpen(true)
              }}
              className="text-rose-300 hover:bg-rose-500/15 hover:text-rose-200"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('meetingDetails.deleteMeeting')}</span>
            </Button>
          </div>
        )}
      </div>

      {loading ? (
        <div className="space-y-4">
          <div className="mm-glass-card h-36 rounded-2xl p-6">
            <div className="mm-shimmer h-6 w-1/3 rounded" />
            <div className="mm-shimmer mt-4 h-8 w-2/3 rounded" />
          </div>
          <div className="mm-glass-card h-44 rounded-2xl p-6">
            <div className="mm-shimmer h-5 w-1/4 rounded" />
            <div className="mm-shimmer mt-4 h-24 rounded-xl" />
          </div>
          <div className="mm-glass-card h-44 rounded-2xl p-6">
            <div className="mm-shimmer h-5 w-1/4 rounded" />
            <div className="mm-shimmer mt-4 h-24 rounded-xl" />
          </div>
        </div>
      ) : error ? (
        <Card className="border-rose-400/35 bg-rose-500/10">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" aria-hidden="true" />
              <div>
                <h2 className="font-display text-base font-semibold text-white">
                  {t('meetingDetails.loadErrorTitle')}
                </h2>
                <p className="mt-1 text-sm text-rose-200">{error}</p>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-2.5">
              <Button variant="secondary" size="sm" onClick={loadMeeting}>
                {t('common.retry')}
              </Button>
              <Link
                to="/meetings"
                className="inline-flex h-9 items-center rounded-xl bg-gradient-to-r from-indigo-500 to-cyan-500 px-3 text-xs font-semibold text-white hover:from-indigo-400 hover:to-cyan-400"
              >
                {t('meetingDetails.returnToMeetings')}
              </Link>
            </div>
          </div>
        </Card>
      ) : (
        meeting && (
          <>
            {/* Meeting Header & Metadata Hero */}
            <div className="mm-gradient-border relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#111940] via-[#151C49] to-[#0B1E38] p-6 shadow-2xl shadow-indigo-950/55">
              <div
                className="pointer-events-none absolute -end-20 -top-20 h-60 w-60 rounded-full bg-cyan-500/15 blur-3xl"
                aria-hidden="true"
              />
              <div className="relative z-10 flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <StatusBadge tone={statusMeta.tone} dot>
                      {statusMeta.label}
                    </StatusBadge>
                    <span className="rounded-full border border-white/10 bg-white/[0.06] px-2.5 py-0.5 font-mono text-xs font-medium text-slate-300">
                      {t('common.meetingNumber', { id: meeting.id })}
                    </span>
                  </div>
                  <h2 dir="auto" className="font-display text-2xl font-extrabold tracking-tight text-white sm:text-3xl">
                    {meeting.title}
                  </h2>
                </div>
              </div>

              <div className="relative z-10 mt-6 grid gap-3 border-t border-white/10 pt-5 text-xs text-slate-300 sm:grid-cols-3">
                <div className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-[#070B1E]/60 px-3.5 py-2.5">
                  <Calendar className="h-4 w-4 shrink-0 text-indigo-300" aria-hidden="true" />
                  <div>
                    <p className="font-medium text-slate-400">
                      {t('meetingDetails.meetingDate')}
                    </p>
                    <p className="mt-0.5 font-semibold text-white">
                      {formatMeetingDate(meeting.meeting_date, uiLanguage, t)}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-[#070B1E]/60 px-3.5 py-2.5">
                  <Clock className="h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
                  <div>
                    <p className="font-medium text-slate-400">{t('meetingDetails.createdAt')}</p>
                    <p className="mt-0.5 font-semibold text-white">
                      {formatMeetingDate(meeting.created_at, uiLanguage, t)}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-3 rounded-xl border border-white/[0.07] bg-[#070B1E]/60 px-3.5 py-2.5">
                  <Globe className="h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
                  <div>
                    <p className="font-medium text-slate-400">
                      {t('meetingDetails.languageAndDuration')}
                    </p>
                    <p className="mt-0.5 font-semibold text-white">
                      {languageLabel || t('common.notSpecified')}
                      {durationLabel ? ` • ${durationLabel}` : ''}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {(meeting.status !== 'completed' || effectiveStatusData?.error_message) &&
              effectiveStatusData && (
                <ProcessingStatusCard
                  statusData={effectiveStatusData}
                  polling={statusPolling}
                  pollError={statusPollError}
                  onRetry={retryPolling}
                />
              )}

            {/* AI Summary */}
            <Card className="border-indigo-400/20">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-indigo-400/30 bg-gradient-to-br from-indigo-500/25 to-violet-500/20 text-indigo-300">
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                  </div>
                  <div>
                    <h3 className="font-display text-base font-semibold text-white">
                      {t('meetingDetails.summaryTitle')}
                    </h3>
                    <p className="text-xs text-slate-400">
                      {t('meetingDetails.summarySubtitle')}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {parsedSummary.overview && parsedSummary.overview !== parsedSummary.raw && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setShowFullSummary((prev) => !prev)}
                    >
                      {showFullSummary
                        ? t('meetingDetails.showOverview')
                        : t('meetingDetails.showFullText')}
                    </Button>
                  )}
                  <CopyButton text={summaryText} label={t('meetingDetails.copySummary')} />
                  {Boolean(summaryText.trim()) && (
                    <DownloadSummaryPdfButton
                      meeting={meeting}
                      summaryText={summaryText}
                      parsedSummary={parsedSummary}
                      actionItems={actionItems}
                      decisions={decisions}
                      followUps={followUps}
                      languageLabel={languageLabel}
                      durationSeconds={effectiveStatusData?.duration_seconds}
                      onSuccess={(filename) => {
                        setPdfError('')
                        setPdfNotice(t('meetingDetails.pdf.successMessage', { filename }))
                        window.setTimeout(() => setPdfNotice(''), 4000)
                      }}
                      onError={(message) => {
                        setPdfNotice('')
                        setPdfError(message)
                      }}
                    />
                  )}
                </div>
              </div>

              {pdfNotice && (
                <div
                  role="status"
                  className="mb-4 flex items-start gap-2 rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-3.5 py-2.5 text-xs font-medium text-emerald-200"
                >
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
                  <span>{pdfNotice}</span>
                </div>
              )}

              {pdfError && (
                <div
                  role="alert"
                  className="mb-4 flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-2.5 text-xs font-medium text-rose-200"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
                  <span>{pdfError}</span>
                </div>
              )}

              {summaryText ? (
                <div
                  dir="auto"
                  className="whitespace-pre-line rounded-xl border border-white/[0.08] bg-[#070B1E]/80 p-4 text-sm leading-relaxed text-slate-200"
                >
                  {showFullSummary ? parsedSummary.raw : parsedSummary.overview}
                </div>
              ) : (
                <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
                  <p className="text-sm font-medium text-slate-200">
                    {t('meetingDetails.noSummaryTitle')}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    {meeting.status === 'processing'
                      ? t('meetingDetails.noSummaryProcessing')
                      : t('meetingDetails.noSummaryDefault')}
                  </p>
                </div>
              )}
            </Card>

            {/* Key Discussion Points */}
            <Card>
              <div className="mb-4 flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
                  <ListChecks className="h-4 w-4" aria-hidden="true" />
                </div>
                <div>
                  <h3 className="font-display text-base font-semibold text-white">
                    {t('meetingDetails.keyPointsTitle')}
                  </h3>
                  <p className="text-xs text-slate-400">
                    {t('meetingDetails.keyPointsSubtitle', {
                      count: formatLocalizedNumber(keyPoints.length, uiLanguage),
                    })}
                  </p>
                </div>
              </div>

              {keyPoints.length > 0 ? (
                <ul className="space-y-2.5">
                  {keyPoints.map((point, index) => (
                    <li
                      key={`${index}-${point.slice(0, 24)}`}
                      className="flex items-start gap-3 rounded-xl border border-white/[0.07] bg-[#080E23]/75 px-4 py-3 text-sm text-slate-200 transition-colors hover:border-cyan-400/25"
                    >
                      <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-gradient-to-r from-cyan-400 to-indigo-400 shadow-[0_0_8px_rgba(34,211,238,0.8)]" />
                      <span dir="auto">{point}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-7 text-center">
                  <p className="text-sm font-medium text-slate-200">
                    {t('meetingDetails.noKeyPointsTitle')}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    {t('meetingDetails.noKeyPointsBody')}
                  </p>
                </div>
              )}
            </Card>

            {/* Action Items & Decisions */}
            <div className="grid gap-6 lg:grid-cols-2">
              <ActionItemsSection
                meetingId={meeting.id}
                meetingTitle={meeting.title}
                items={actionItems}
                loading={false}
                onItemUpdated={(updatedItem) => {
                  setDetails((prev) =>
                    prev
                      ? {
                          ...prev,
                          action_items: prev.action_items.map((item) =>
                            item.id === updatedItem.id ? { ...item, ...updatedItem } : item
                          ),
                        }
                      : prev
                  )
                }}
              />

              <MeetingDecisionsSection
                decisions={decisions}
                meetingTitle={meeting.title}
                meetingDate={meeting.meeting_date}
                loading={false}
              />
            </div>

            {/* Follow-up Items */}
            <Card>
              <div className="mb-4 flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-rose-400/30 bg-rose-500/15 text-rose-300">
                  <CalendarClock className="h-4 w-4" aria-hidden="true" />
                </div>
                <div>
                  <h3 className="font-display text-base font-semibold text-white">
                    {t('meetingDetails.followUpsTitle')}
                  </h3>
                  <p className="text-xs text-slate-400">
                    {t('meetingDetails.followUpsSubtitle', {
                      count: formatLocalizedNumber(followUps.length, uiLanguage),
                    })}
                  </p>
                </div>
              </div>

              {followUps.length > 0 ? (
                <ul className="space-y-2.5">
                  {followUps.map((item) => (
                    <li
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.08] bg-[#080E23]/75 px-4 py-3 text-sm text-slate-200"
                    >
                      <span dir="auto">{item.description}</span>
                      <span className="rounded-lg border border-white/10 bg-white/[0.05] px-2.5 py-0.5 text-xs font-medium text-cyan-200">
                        {item.follow_up_date || t('meetingDetails.noDateSpecified')}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-7 text-center">
                  <p className="text-sm font-medium text-slate-200">
                    {t('meetingDetails.noFollowUpsTitle')}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    {t('meetingDetails.noFollowUpsBody')}
                  </p>
                </div>
              )}
            </Card>

            {/* Expandable Original Transcript */}
            <Card>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-400/30 bg-blue-500/15 text-blue-300">
                    <MessageSquareText className="h-4 w-4" aria-hidden="true" />
                  </div>
                  <div>
                    <h3 className="font-display text-base font-semibold text-white">
                      {t('meetingDetails.transcriptTitle')}
                    </h3>
                    <p className="text-xs text-slate-400">
                      {t('meetingDetails.transcriptSubtitle')}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <CopyButton text={transcriptText} label={t('meetingDetails.copyTranscript')} />
                  {transcriptIsLong && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setTranscriptExpanded((prev) => !prev)}
                      aria-expanded={transcriptExpanded}
                    >
                      {transcriptExpanded ? (
                        <>
                          <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t('meetingDetails.collapse')}</span>
                        </>
                      ) : (
                        <>
                          <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t('meetingDetails.expandTranscript')}</span>
                        </>
                      )}
                    </Button>
                  )}
                </div>
              </div>

              {transcriptText ? (
                <div className="space-y-3">
                  <div
                    dir="auto"
                    className="whitespace-pre-wrap rounded-xl border border-white/[0.08] bg-[#070B1E]/80 p-4 font-normal text-sm leading-relaxed text-slate-200"
                  >
                    {displayedTranscript}
                  </div>
                  {transcriptIsLong && !transcriptExpanded && (
                    <button
                      type="button"
                      onClick={() => setTranscriptExpanded(true)}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-cyan-300 transition-colors hover:text-cyan-200"
                    >
                      <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        {t('meetingDetails.readAllChars', {
                          count: formatLocalizedNumber(transcriptText.length, uiLanguage),
                        })}
                      </span>
                    </button>
                  )}
                </div>
              ) : (
                <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
                  <p className="text-sm font-medium text-slate-200">
                    {t('meetingDetails.noTranscriptTitle')}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    {t('meetingDetails.noTranscriptBody')}
                  </p>
                </div>
              )}
            </Card>

            {/* Multilingual Transcript Translation */}
            <MeetingTranslationSection
              meetingId={meeting.id}
              originalTranscript={transcriptText}
              originalLanguageCode={languageCode}
            />

            {/* Text-to-Speech Generation & Audio Retrieval */}
            <MeetingTtsSection
              meetingId={meeting.id}
              originalTranscript={transcriptText}
              originalSummary={summaryText}
              originalLanguageCode={languageCode}
            />
          </>
        )
      )}

      <ConfirmDialog
        open={confirmOpen}
        title={t('meetingDetails.deleteTitle')}
        description={
          meeting
            ? t('meetingDetails.deleteDescription', { title: meeting.title })
            : ''
        }
        confirmLabel={t('meetingDetails.deleteConfirm')}
        loading={deleting}
        error={deleteError}
        onCancel={() => {
          if (!deleting) {
            setConfirmOpen(false)
            setDeleteError('')
          }
        }}
        onConfirm={handleDelete}
      />
    </div>
  )
}
