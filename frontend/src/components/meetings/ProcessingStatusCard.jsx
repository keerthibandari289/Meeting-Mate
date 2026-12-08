import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Layers,
  Loader2,
  RefreshCw,
} from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import {
  BACKEND_PIPELINE_STAGES,
  formatDurationSeconds,
  getMeetingStatusMeta,
  getProcessingStageLabel,
} from '../../utils/meetingUtils'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { StatusBadge } from '../common/StatusBadge'

export function ProcessingStatusCard({
  statusData,
  polling = false,
  pollError = '',
  onRetry,
  className = '',
}) {
  const { t, uiLanguage } = useTranslation()

  if (!statusData) return null

  const effectiveStatus = statusData.meeting_status || statusData.status
  const statusMeta = getMeetingStatusMeta(effectiveStatus, t)
  const stageLabel = getProcessingStageLabel(statusData.stage, t)
  const pct =
    typeof statusData.progress_percentage === 'number'
      ? Math.max(0, Math.min(100, Math.round(statusData.progress_percentage)))
      : 0

  const isFailed = effectiveStatus === 'failed' || statusData.status === 'failed'
  const isCompleted = effectiveStatus === 'completed' || statusData.status === 'completed'
  const durationLabel = formatDurationSeconds(statusData.duration_seconds, t, uiLanguage)

  const currentStageIndex = BACKEND_PIPELINE_STAGES.findIndex(
    (s) => s.key === statusData.stage
  )

  return (
    <Card className={`space-y-4 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div
            className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border ${
              isFailed
                ? 'border-rose-400/30 bg-rose-500/15 text-rose-300'
                : isCompleted
                  ? 'border-emerald-400/30 bg-emerald-500/15 text-emerald-300'
                  : 'border-cyan-400/30 bg-cyan-500/15 text-cyan-300'
            }`}
          >
            {isFailed ? (
              <AlertCircle className="h-5 w-5" aria-hidden="true" />
            ) : isCompleted ? (
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            ) : (
              <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
            )}
          </div>

          <div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone={statusMeta.tone} dot>
                {statusMeta.label}
              </StatusBadge>
              <span className="font-mono text-xs font-medium text-slate-400">
                {t('common.meetingNumber', { id: statusData.meeting_id })}
              </span>
              {polling && !isCompleted && !isFailed && (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-cyan-300">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-cyan-400" />
                  {t('meetingDetails.pipeline.liveUpdates')}
                </span>
              )}
            </div>
            <h3 className="mt-1.5 font-display text-base font-semibold text-white">
              {stageLabel}
            </h3>
          </div>
        </div>

        <div className="text-end">
          <span className="font-display text-2xl font-extrabold tabular-nums text-white">
            {formatLocalizedNumber(pct, uiLanguage)}%
          </span>
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            {t('meetingDetails.pipeline.progress')}
          </p>
        </div>
      </div>

      <div
        className="h-2.5 w-full overflow-hidden rounded-full bg-white/[0.08] p-0.5"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            isFailed
              ? 'bg-gradient-to-r from-rose-500 to-pink-500'
              : isCompleted
                ? 'bg-gradient-to-r from-emerald-400 to-cyan-400'
                : 'bg-gradient-to-r from-indigo-500 via-blue-400 to-cyan-400'
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="grid gap-3 rounded-xl border border-white/[0.08] bg-[#070B1E]/75 p-3.5 text-xs text-slate-300 sm:grid-cols-3">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 shrink-0 text-indigo-300" aria-hidden="true" />
          <span>
            {t('meetingDetails.pipeline.chunks')}{' '}
            <strong className="font-mono text-white">
              {statusData.total_chunks > 0
                ? `${formatLocalizedNumber(statusData.completed_chunks, uiLanguage)} / ${formatLocalizedNumber(statusData.total_chunks, uiLanguage)}`
                : t('meetingDetails.pipeline.pendingSegmentation')}
            </strong>
            {statusData.failed_chunks > 0 && (
              <span className="ms-1 text-rose-300">
                {t('meetingDetails.pipeline.chunksFailed', {
                  count: formatLocalizedNumber(statusData.failed_chunks, uiLanguage),
                })}
              </span>
            )}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
          <span>
            {t('meetingDetails.pipeline.duration')}{' '}
            <strong className="text-white">
              {durationLabel || t('meetingDetails.pipeline.calculating')}
            </strong>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="font-medium text-slate-400">
            {t('meetingDetails.pipeline.format')}
          </span>
          <strong className="text-cyan-200">
            {statusData.audio_format || t('meetingDetails.pipeline.detecting')}
          </strong>
        </div>
      </div>

      {!isFailed && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {BACKEND_PIPELINE_STAGES.map((step, idx) => {
            const done = isCompleted || (currentStageIndex >= 0 && idx < currentStageIndex)
            const current = !isCompleted && idx === currentStageIndex
            return (
              <span
                key={step.key}
                className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  done
                    ? 'border-emerald-400/30 bg-emerald-500/15 text-emerald-200'
                    : current
                      ? 'border-cyan-400/45 bg-cyan-500/20 text-cyan-200 shadow-sm shadow-cyan-500/20'
                      : 'border-white/[0.08] bg-white/[0.03] text-slate-500'
                }`}
              >
                {t(step.labelKey)}
              </span>
            )
          })}
        </div>
      )}

      {isFailed && statusData.error_message && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3.5 py-3 text-xs font-medium text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
          <span>{statusData.error_message}</span>
        </div>
      )}

      {pollError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/35 bg-amber-500/15 px-3.5 py-2.5 text-xs font-medium text-amber-200"
        >
          <span>{pollError}</span>
          {onRetry && (
            <Button variant="secondary" size="sm" onClick={onRetry}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t('meetingDetails.pipeline.retryStatus')}</span>
            </Button>
          )}
        </div>
      )}
    </Card>
  )
}
