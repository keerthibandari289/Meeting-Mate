import { Loader2, XCircle } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { formatFileSize } from '../../utils/audioValidation'
import { Button } from '../common/Button'

export function UploadProgressPanel({
  phase,
  percentage = 0,
  loadedBytes = 0,
  totalBytes = 0,
  canCancel = false,
  onCancel,
}) {
  const { t, uiLanguage } = useTranslation()
  const safePercent = Math.max(0, Math.min(100, Math.round(percentage)))
  const isQueueing = phase === 'queueing'

  return (
    <div
      role="status"
      aria-live="polite"
      className="mm-scale-in space-y-3 rounded-2xl border border-cyan-400/30 bg-gradient-to-r from-indigo-500/15 via-blue-500/10 to-cyan-500/12 p-4 backdrop-blur-md"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 text-sm font-semibold text-white">
          <Loader2 className="h-4 w-4 animate-spin text-cyan-300 shrink-0" aria-hidden="true" />
          <span>
            {isQueueing ? t('upload.progress.queueing') : t('upload.progress.uploading')}
          </span>
        </div>

        <span className="font-mono text-sm font-bold tabular-nums text-cyan-300">
          {formatLocalizedNumber(safePercent, uiLanguage)}%
        </span>
      </div>

      <div
        className="h-2.5 w-full overflow-hidden rounded-full bg-white/[0.08] p-0.5"
        role="progressbar"
        aria-valuenow={safePercent}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="h-full rounded-full bg-gradient-to-r from-indigo-400 via-blue-400 to-cyan-300 shadow-[0_0_12px_rgba(34,211,238,0.6)] transition-all duration-200"
          style={{ width: `${safePercent}%` }}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
        <span className="font-mono">
          {totalBytes > 0
            ? t('upload.progress.transferred', {
                loaded: formatFileSize(loadedBytes, uiLanguage),
                total: formatFileSize(totalBytes, uiLanguage),
              })
            : t('upload.progress.preparing')}
        </span>

        {canCancel && !isQueueing && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onCancel}
            className="text-rose-300 hover:bg-rose-500/15 hover:text-rose-200"
          >
            <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t('upload.progress.cancelUpload')}</span>
          </Button>
        )}
      </div>
    </div>
  )
}
