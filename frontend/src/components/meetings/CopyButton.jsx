import { useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { Button } from '../common/Button'

export function CopyButton({ text, label, size = 'sm' }) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  const resolvedLabel = label || t('common.copy')

  const handleCopy = async () => {
    if (!text) return
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      // Clipboard API can be blocked in non-HTTPS contexts
    }
  }

  return (
    <Button
      variant="secondary"
      size={size}
      disabled={!text}
      onClick={handleCopy}
      aria-label={copied ? t('common.copiedAria', { label: resolvedLabel }) : resolvedLabel}
    >
      {copied ? (
        <>
          <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
          <span className="text-emerald-300">{t('common.copied')}</span>
        </>
      ) : (
        <>
          <Copy className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
          <span>{resolvedLabel}</span>
        </>
      )}
    </Button>
  )
}
