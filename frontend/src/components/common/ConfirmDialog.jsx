import { useEffect } from 'react'
import { AlertTriangle, X } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from './Button'

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  cancelLabel,
  variant = 'danger',
  loading = false,
  error = '',
  onConfirm,
  onCancel,
}) {
  const { t } = useTranslation()

  useEffect(() => {
    if (!open) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !loading) {
        onCancel?.()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, loading, onCancel])

  if (!open) return null

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#030511]/75 p-4 backdrop-blur-md"
    >
      <div className="mm-scale-in mm-glass-card w-full max-w-md rounded-2xl border border-white/15 p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-rose-400/30 bg-rose-500/15 text-rose-300">
              <AlertTriangle className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h3 id="confirm-dialog-title" className="font-display text-base font-semibold text-white">
                {title || t('confirmDialog.defaultTitle')}
              </h3>
              {description && (
                <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{description}</p>
              )}
            </div>
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={onCancel}
            aria-label={t('confirmDialog.closeAria')}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-white/10 hover:text-white disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error && (
          <p className="mt-4 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs font-medium text-rose-200">
            {error}
          </p>
        )}

        <div className="mt-6 flex items-center justify-end gap-2.5 border-t border-white/[0.08] pt-4">
          <Button variant="secondary" onClick={onCancel} disabled={loading}>
            {cancelLabel || t('confirmDialog.defaultCancel')}
          </Button>
          <Button variant={variant} onClick={onConfirm} loading={loading}>
            {confirmLabel || t('confirmDialog.defaultConfirm')}
          </Button>
        </div>
      </div>
    </div>
  )
}
