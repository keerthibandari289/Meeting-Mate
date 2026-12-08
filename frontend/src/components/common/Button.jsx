import { Loader2 } from 'lucide-react'

const VARIANTS = {
  primary:
    'bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 text-white shadow-lg shadow-indigo-500/25 ring-1 ring-white/15 hover:-translate-y-[1px] hover:from-indigo-400 hover:via-blue-400 hover:to-cyan-400 hover:shadow-xl hover:shadow-cyan-500/25 disabled:opacity-50',
  secondary:
    'bg-white/[0.06] text-slate-100 border border-white/12 backdrop-blur-md hover:-translate-y-[1px] hover:bg-white/[0.11] hover:border-cyan-400/35 disabled:text-slate-500 disabled:opacity-60',
  outline:
    'bg-transparent text-cyan-300 border border-indigo-400/40 hover:-translate-y-[1px] hover:bg-indigo-500/15 hover:border-cyan-400/55 hover:text-white disabled:opacity-50',
  ghost:
    'bg-transparent text-slate-300 hover:bg-white/[0.07] hover:text-white disabled:opacity-45',
  danger:
    'bg-gradient-to-r from-rose-600 to-pink-600 text-white shadow-lg shadow-rose-600/25 ring-1 ring-white/15 hover:-translate-y-[1px] hover:from-rose-500 hover:to-pink-500 disabled:opacity-50',
}

const SIZES = {
  sm: 'h-9 px-3.5 text-xs gap-1.5',
  md: 'h-10 px-4 text-sm gap-2',
  lg: 'h-11 px-5 text-sm gap-2',
  icon: 'h-9 w-9 p-0',
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  className = '',
  type = 'button',
  ...props
}) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center rounded-xl font-semibold transition-all duration-150 active:translate-y-0 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#060918] disabled:cursor-not-allowed disabled:hover:translate-y-0 disabled:active:scale-100 ${
        VARIANTS[variant] || VARIANTS.primary
      } ${SIZES[size] || SIZES.md} ${className}`}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />}
      {children}
    </button>
  )
}
