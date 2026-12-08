import { AudioWaveform } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'

export function BrandLogo({ compact = false }) {
  const { t } = useTranslation()

  return (
    <div className="flex items-center gap-3 select-none">
      <div className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 via-blue-500 to-cyan-400 text-white shadow-lg shadow-indigo-500/30 ring-1 ring-white/25">
        <AudioWaveform className="h-5 w-5" aria-hidden="true" />
        <span
          className="absolute -end-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-rose-400 ring-2 ring-[#070B1E]"
          aria-hidden="true"
        />
      </div>
      {!compact && (
        <div className="flex flex-col leading-tight">
          <span className="font-display text-base font-bold tracking-tight text-white">
            {t('common.appName')}
          </span>
          <span className="bg-gradient-to-r from-cyan-300 to-indigo-300 bg-clip-text text-[11px] font-semibold text-transparent">
            {t('common.workspaceSubtitle')}
          </span>
        </div>
      )}
    </div>
  )
}
