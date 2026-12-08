import { Loader2 } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { BrandLogo } from './BrandLogo'

export function LoadingScreen({ message, messageKey = 'loadingScreen.verifyingSession' }) {
  const { t } = useTranslation()
  const displayMessage = message || t(messageKey)
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#060918] px-4">
      <div
        className="pointer-events-none absolute -top-24 left-1/2 h-80 w-80 -translate-x-1/2 rounded-full bg-indigo-600/25 blur-[110px]"
        aria-hidden="true"
      />
      <div className="mm-scale-in mm-glass-card relative flex flex-col items-center gap-5 rounded-2xl px-9 py-8">
        <BrandLogo />
        <div className="flex items-center gap-2.5 text-sm font-medium text-slate-300">
          <Loader2 className="h-4 w-4 animate-spin text-cyan-400" aria-hidden="true" />
          <span>{displayMessage}</span>
        </div>
      </div>
    </div>
  )
}
