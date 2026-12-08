import { useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'

export function InputField({
  id,
  label,
  type = 'text',
  icon: Icon,
  error,
  hint,
  className = '',
  ...props
}) {
  const { t } = useTranslation()
  const [showPassword, setShowPassword] = useState(false)
  const isPassword = type === 'password'
  const effectiveType = isPassword && showPassword ? 'text' : type

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-xs font-semibold uppercase tracking-wide text-slate-300">
          {label}
        </label>
      )}
      <div className="group relative">
        {Icon && (
          <Icon
            className="pointer-events-none absolute start-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400 transition-colors duration-150 group-focus-within:text-cyan-400"
            aria-hidden="true"
          />
        )}
        <input
          id={id}
          type={effectiveType}
          aria-invalid={Boolean(error)}
          className={`w-full rounded-xl border bg-[#090F24]/95 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 transition-all duration-150 focus:outline-none focus:ring-2 focus:ring-offset-0 disabled:cursor-not-allowed disabled:opacity-55 ${
            Icon ? 'ps-10' : 'ps-3.5'
          } ${isPassword ? 'pe-11' : 'pe-3.5'} ${
            error
              ? 'border-rose-400/65 focus:border-rose-400 focus:shadow-[0_0_0_3px_rgba(244,63,94,0.16)] focus:ring-rose-500/20'
              : 'border-white/12 hover:border-white/25 focus:border-cyan-400/75 focus:bg-[#0B1430] focus:shadow-[0_0_0_3px_rgba(34,211,238,0.14)] focus:ring-cyan-400/20'
          } ${className}`}
          {...props}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setShowPassword((prev) => !prev)}
            aria-label={showPassword ? t('auth.inputs.hidePassword') : t('auth.inputs.showPassword')}
            className="absolute end-2 top-1/2 -translate-y-1/2 rounded-lg border border-transparent p-1.5 text-slate-400 transition-all hover:border-white/10 hover:bg-white/[0.08] hover:text-cyan-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          >
            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        )}
      </div>
      {error && <p className="text-xs font-medium text-rose-400">{error}</p>}
      {!error && hint && <p className="text-xs text-slate-400">{hint}</p>}
    </div>
  )
}
