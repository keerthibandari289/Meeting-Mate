export function Card({
  children,
  title,
  subtitle,
  actions,
  className = '',
  padding = 'p-6',
  variant = 'default',
  ...props
}) {
  const hasHeader = Boolean(title || subtitle || actions)
  const variantClass =
    variant === 'interactive'
      ? 'mm-glass-card transition-all duration-200 hover:-translate-y-0.5 hover:border-cyan-400/35 hover:shadow-[0_24px_54px_-22px_rgba(6,182,212,0.32)]'
      : variant === 'subtle'
        ? 'mm-glass-subtle backdrop-blur-md'
        : variant === 'featured'
          ? 'mm-glass-card mm-gradient-border'
          : 'mm-glass-card'

  return (
    <div
      className={`relative rounded-2xl ${variantClass} ${padding} ${className}`}
      {...props}
    >
      {hasHeader && (
        <div className="mb-5 flex flex-col justify-between gap-3 border-b border-white/[0.08] pb-4 sm:flex-row sm:items-start">
          {(title || subtitle) && (
            <div className="min-w-0">
              {title && (
                <h3 className="font-display text-base font-semibold tracking-tight text-white">
                  {title}
                </h3>
              )}
              {subtitle && (
                <p className="mt-1 text-xs text-slate-400">{subtitle}</p>
              )}
            </div>
          )}
          {actions && <div className="shrink-0">{actions}</div>}
        </div>
      )}
      {children}
    </div>
  )
}
