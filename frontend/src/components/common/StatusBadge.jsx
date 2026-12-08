const STATUS_STYLES = {
  blue: 'bg-cyan-500/15 text-cyan-200 border-cyan-400/30',
  green: 'bg-emerald-500/15 text-emerald-200 border-emerald-400/30',
  amber: 'bg-amber-500/15 text-amber-200 border-amber-400/30',
  red: 'bg-rose-500/15 text-rose-200 border-rose-400/30',
  violet: 'bg-violet-500/15 text-violet-200 border-violet-400/30',
  slate: 'bg-white/[0.06] text-slate-300 border-white/12',
}

const DOT_STYLES = {
  green: 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.8)]',
  red: 'bg-rose-400 shadow-[0_0_8px_rgba(251,113,133,0.8)]',
  amber: 'bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.8)]',
  violet: 'bg-violet-400 shadow-[0_0_8px_rgba(167,139,250,0.8)]',
  slate: 'bg-slate-400',
  blue: 'bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)]',
}

export function StatusBadge({ children, tone = 'blue', dot = false, className = '' }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium backdrop-blur-sm ${
        STATUS_STYLES[tone] || STATUS_STYLES.blue
      } ${className}`}
    >
      {dot && (
        <span
          className={`h-1.5 w-1.5 rounded-full ${DOT_STYLES[tone] || DOT_STYLES.blue}`}
        />
      )}
      {children}
    </span>
  )
}
