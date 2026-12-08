import { useRef, useState } from 'react'
import { FileAudio, Sparkles, Trash2, UploadCloud } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import {
  AUDIO_ACCEPT_ATTRIBUTE,
  MAX_UPLOAD_BYTES,
  formatFileSize,
} from '../../utils/audioValidation'
import { Button } from '../common/Button'
import { StatusBadge } from '../common/StatusBadge'

export function AudioDropzone({
  file,
  fileFormat,
  disabled = false,
  validating = false,
  onSelectFile,
  onRemoveFile,
}) {
  const { t, uiLanguage } = useTranslation()
  const inputRef = useRef(null)
  const [isDragging, setIsDragging] = useState(false)

  const handleFiles = (fileList) => {
    if (disabled || !fileList || fileList.length === 0) return
    onSelectFile?.(fileList[0])
  }

  const handleDragEnter = (event) => {
    event.preventDefault()
    event.stopPropagation()
    if (!disabled) setIsDragging(true)
  }

  const handleDragOver = (event) => {
    event.preventDefault()
    event.stopPropagation()
    if (!disabled && !isDragging) setIsDragging(true)
  }

  const handleDragLeave = (event) => {
    event.preventDefault()
    event.stopPropagation()
    if (event.currentTarget.contains(event.relatedTarget)) return
    setIsDragging(false)
  }

  const handleDrop = (event) => {
    event.preventDefault()
    event.stopPropagation()
    setIsDragging(false)
    if (disabled) return
    handleFiles(event.dataTransfer?.files)
  }

  const openFilePicker = () => {
    if (disabled || !inputRef.current) return
    inputRef.current.value = ''
    inputRef.current.click()
  }

  return (
    <div className="space-y-3">
      <input
        ref={inputRef}
        id="audio-upload-file"
        name="audio_file"
        type="file"
        accept={AUDIO_ACCEPT_ATTRIBUTE}
        disabled={disabled}
        onChange={(e) => handleFiles(e.target.files)}
        className="sr-only"
        aria-label={t('upload.dropzone.chooseFileAria')}
      />

      {!file ? (
        <div
          onDragEnter={handleDragEnter}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`group relative flex flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed px-6 py-12 text-center transition-all duration-200 ${
            isDragging
              ? 'border-cyan-400 bg-cyan-500/12 shadow-[0_0_40px_-10px_rgba(34,211,238,0.45)]'
              : 'border-white/18 bg-[#090F24]/75 hover:border-indigo-400/60 hover:bg-indigo-500/[0.08]'
          } ${disabled ? 'pointer-events-none opacity-60' : ''}`}
        >
          <div
            className="pointer-events-none absolute -top-16 h-40 w-40 rounded-full bg-indigo-500/15 blur-3xl transition-opacity group-hover:bg-cyan-500/20"
            aria-hidden="true"
          />

          <div
            className={`relative flex h-16 w-16 items-center justify-center rounded-2xl border border-indigo-400/35 bg-gradient-to-br from-indigo-500/25 via-blue-500/20 to-cyan-500/25 text-cyan-300 shadow-lg shadow-indigo-500/20 transition-transform duration-200 group-hover:scale-105 ${
              isDragging ? 'scale-110' : 'mm-float'
            }`}
          >
            <UploadCloud className="h-8 w-8" aria-hidden="true" />
          </div>

          <p className="relative mt-5 font-display text-base font-semibold text-white">
            {isDragging ? t('upload.dropzone.dropHere') : t('upload.dropzone.dragAndDrop')}
          </p>
          <p className="relative mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
            {t('upload.dropzone.supportedFormats', {
              maxSize: formatFileSize(MAX_UPLOAD_BYTES, uiLanguage),
              maxBytes: formatLocalizedNumber(MAX_UPLOAD_BYTES, uiLanguage),
            })}
          </p>

          <div className="relative mt-6">
            <Button
              variant="primary"
              onClick={openFilePicker}
              loading={validating}
              disabled={disabled}
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              <span>{t('upload.dropzone.browseFiles')}</span>
            </Button>
          </div>
        </div>
      ) : (
        <div className="mm-scale-in flex flex-col justify-between gap-4 rounded-2xl border border-cyan-400/30 bg-gradient-to-r from-indigo-500/12 via-blue-500/10 to-cyan-500/10 p-4 backdrop-blur-md sm:flex-row sm:items-center">
          <div className="flex min-w-0 items-center gap-3.5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 text-white shadow-lg shadow-indigo-500/30">
              <FileAudio className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-white">{file.name}</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-300">
                <StatusBadge tone="blue">{fileFormat || t('upload.dropzone.audioFallback')}</StatusBadge>
                <span className="font-mono">{formatFileSize(file.size, uiLanguage)}</span>
                <span className="text-slate-400">
                  {t('upload.dropzone.bytesCount', {
                    bytes: formatLocalizedNumber(file.size, uiLanguage),
                  })}
                </span>
              </div>
            </div>
          </div>

          <Button
            variant="ghost"
            size="sm"
            onClick={onRemoveFile}
            disabled={disabled}
            aria-label={t('upload.dropzone.removeAria', { filename: file.name })}
            className="shrink-0 text-rose-300 hover:bg-rose-500/15 hover:text-rose-200"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            <span>{t('common.remove')}</span>
          </Button>
        </div>
      )}
    </div>
  )
}
