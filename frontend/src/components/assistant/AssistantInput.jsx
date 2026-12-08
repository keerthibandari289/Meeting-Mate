import { SendHorizontal } from 'lucide-react'
import { useLanguage } from '../../context/LanguageContext'

export function AssistantInput({
  value,
  onChange,
  onSubmit,
  disabled = false,
  inputRef,
}) {
  const { t } = useLanguage()

  const canSend = !disabled && Boolean(value?.trim())

  const handleSubmit = (event) => {
    event.preventDefault()
    if (!canSend) return
    onSubmit()
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-center gap-2 border-t border-white/[0.08] bg-[#080D20]/95 p-3"
    >
      <input
        ref={inputRef}
        id="assistant-chat-input"
        type="text"
        value={value}
        maxLength={2000}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        placeholder={t('assistant.inputPlaceholder')}
        aria-label={t('assistant.inputAria')}
        className="min-w-0 flex-1 rounded-xl border border-white/12 bg-[#0E1633]/90 px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-400 transition-colors focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-60"
      />
      <button
        type="submit"
        disabled={!canSend}
        aria-label={t('assistant.sendButton')}
        className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 text-white shadow-md shadow-indigo-500/25 transition-all hover:from-indigo-400 hover:via-blue-400 hover:to-cyan-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 disabled:cursor-not-allowed disabled:opacity-45"
      >
        <SendHorizontal className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
      </button>
    </form>
  )
}
