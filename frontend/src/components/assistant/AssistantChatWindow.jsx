import { useEffect, useRef } from 'react'
import { AlertCircle, Bot, Loader2, Minus, RotateCcw, Sparkles, X } from 'lucide-react'
import { useLanguage } from '../../context/LanguageContext'
import { AssistantInput } from './AssistantInput'
import { AssistantMessage } from './AssistantMessage'

const SUGGESTION_KEYS = [
  'assistant.suggestions.summarize',
  'assistant.suggestions.pendingActions',
  'assistant.suggestions.lastDecisions',
]

export function AssistantChatWindow({
  messages,
  inputValue,
  onInputChange,
  onSendMessage,
  onClearConversation,
  onMinimize,
  onClose,
  onSourceClick,
  isLoading = false,
  errorMessage = '',
  inputRef,
}) {
  const { t } = useLanguage()
  const messagesEndRef = useRef(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' })
  }, [messages, isLoading, errorMessage])

  const showQuickPrompts = messages.length <= 1 && !isLoading

  return (
    <section
      aria-label={t('assistant.windowTitle')}
      className="mm-scale-in fixed bottom-22 end-3 z-40 flex h-[min(74dvh,590px)] w-[calc(100vw-1.5rem)] flex-col overflow-hidden rounded-2xl border border-indigo-400/30 bg-[#090F24]/95 shadow-2xl shadow-indigo-950/90 ring-1 ring-white/10 backdrop-blur-xl sm:bottom-24 sm:end-6 sm:w-[400px] md:w-[420px]"
    >
      {/* Header */}
      <header className="flex items-center justify-between gap-2 border-b border-white/[0.09] bg-gradient-to-r from-[#0F1736] via-[#131B3E] to-[#0E1B3A] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-cyan-400/40 bg-gradient-to-br from-indigo-500/30 via-violet-500/30 to-cyan-500/30 text-cyan-200 shadow-sm shadow-cyan-500/20">
            <Bot className="h-5 w-5" aria-hidden="true" />
            <span
              className="absolute -bottom-0.5 -end-0.5 h-2.5 w-2.5 rounded-full border-2 border-[#0F1736] bg-emerald-400"
              aria-hidden="true"
            />
          </div>
          <div className="min-w-0">
            <h2 className="truncate font-display text-sm font-semibold text-white">
              {t('assistant.windowTitle')}
            </h2>
            <p className="flex items-center gap-1.5 text-[11px] text-emerald-300">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
              <span>{t('assistant.onlineStatus')}</span>
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={onClearConversation}
            title={t('assistant.clearButton')}
            aria-label={t('assistant.clearButton')}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-300 transition-colors hover:bg-white/10 hover:text-cyan-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={onMinimize}
            title={t('assistant.minimizeButton')}
            aria-label={t('assistant.minimizeButton')}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          >
            <Minus className="h-4 w-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={onClose}
            title={t('assistant.closeButton')}
            aria-label={t('assistant.closeButton')}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-300 transition-colors hover:bg-rose-500/20 hover:text-rose-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      {/* Chat Messages */}
      <div className="flex-1 space-y-3.5 overflow-y-auto px-3.5 py-4">
        {messages.map((msg) => (
          <AssistantMessage key={msg.id} message={msg} onSourceClick={onSourceClick} />
        ))}

        {showQuickPrompts && (
          <div className="space-y-1.5 pt-1 ps-9">
            <p className="flex items-center gap-1 text-[11px] font-medium text-slate-400">
              <Sparkles className="h-3 w-3 text-cyan-400" aria-hidden="true" />
              <span>{t('assistant.suggestionsHeading')}</span>
            </p>
            <div className="flex flex-wrap gap-1.5">
              {SUGGESTION_KEYS.map((key) => {
                const promptText = t(key)
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => onSendMessage(promptText)}
                    className="rounded-xl border border-cyan-400/25 bg-cyan-500/10 px-2.5 py-1.5 text-start text-[11px] font-medium text-cyan-200 transition-colors hover:border-cyan-400/50 hover:bg-cyan-500/20"
                  >
                    {promptText}
                  </button>
                )
              })}
            </div>
          </div>
        )}

        {isLoading && (
          <div role="status" className="flex items-start gap-2.5">
            <div
              className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-cyan-400/35 bg-indigo-500/20 text-cyan-300"
              aria-hidden="true"
            >
              <Loader2 className="h-4 w-4 animate-spin" />
            </div>
            <div className="rounded-2xl rounded-es-md border border-white/10 bg-[#0D1530]/90 px-3.5 py-2.5 text-xs text-slate-300">
              {t('assistant.loadingReply')}
            </div>
          </div>
        )}

        {errorMessage && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3 py-2.5 text-xs font-medium text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <AssistantInput
        value={inputValue}
        onChange={onInputChange}
        onSubmit={() => onSendMessage(inputValue)}
        disabled={isLoading}
        inputRef={inputRef}
      />
    </section>
  )
}
