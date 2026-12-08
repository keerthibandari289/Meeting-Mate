import { useState } from 'react'
import { Sparkles } from 'lucide-react'

/**
 * Renders local/static SVG illustrations with lazy loading and a resilient fallback icon.
 */
export function IllustrationImage({
  src,
  alt,
  className = '',
  fallbackClassName = '',
}) {
  const [failed, setFailed] = useState(false)

  if (!src || failed) {
    return (
      <div
        role="img"
        aria-label={alt}
        className={`flex items-center justify-center rounded-2xl border border-white/10 bg-indigo-500/10 text-cyan-300 ${fallbackClassName || className}`}
      >
        <Sparkles className="h-8 w-8" aria-hidden="true" />
      </div>
    )
  }

  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={() => setFailed(true)}
      className={className}
    />
  )
}
