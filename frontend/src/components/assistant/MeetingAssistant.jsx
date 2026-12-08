import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Bot, MessageSquare, Sparkles } from 'lucide-react'
import { useAuth } from '../../hooks/useAuth'
import { useLanguage } from '../../context/LanguageContext'
import { assistantService } from '../../services/assistantService'
import { parseApiError } from '../../utils/errorUtils'
import { AssistantChatWindow } from './AssistantChatWindow'

function createMessage(role, content, sources = []) {
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    role,
    content,
    sources,
  }
}

export function MeetingAssistant() {
  const { isAuthenticated } = useAuth()
  const { t, uiLanguage } = useLanguage()
  const [isOpen, setIsOpen] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const [inputValue, setInputValue] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [messages, setMessages] = useState(() => [
    { id: 'welcome', role: 'assistant', contentKey: 'assistant.welcomeMessage', sources: [] },
  ])

  const inputRef = useRef(null)

  const resolvedMessages = useMemo(
    () =>
      messages.map((msg) =>
        msg.contentKey
          ? { ...msg, content: t(msg.contentKey) }
          : msg,
      ),
    [messages, t],
  )

  useEffect(() => {
    if (isOpen) {
      const timer = window.setTimeout(() => {
        inputRef.current?.focus?.()
      }, 60)
      return () => window.clearTimeout(timer)
    }
    return undefined
  }, [isOpen])

  const handleToggleOpen = useCallback(() => {
    setIsOpen((prev) => !prev)
  }, [])

  const handleMinimize = useCallback(() => {
    setIsOpen(false)
  }, [])

  const handleClearConversation = useCallback(async () => {
    const activeConv = conversationId
    setMessages([{ id: 'welcome', role: 'assistant', contentKey: 'assistant.welcomeMessage', sources: [] }])
    setConversationId(null)
    setErrorMessage('')
    setInputValue('')
    if (activeConv) {
      try {
        await assistantService.clearConversation(activeConv)
      } catch {
        // Ignore cleanup failure when resetting local UI state
      }
    }
  }, [conversationId])

  const handleClose = useCallback(() => {
    setIsOpen(false)
  }, [])

  const handleSendMessage = useCallback(
    async (rawText) => {
      const trimmed = (rawText || '').trim()
      if (!trimmed || isLoading) return
      if (!isAuthenticated) {
        setErrorMessage(t('assistant.loginRequired'))
        return
      }

      setErrorMessage('')
      setInputValue('')
      setMessages((prev) => [...prev, createMessage('user', trimmed)])
      setIsLoading(true)

      try {
        const res = await assistantService.sendMessage({
          message: trimmed,
          conversation_id: conversationId,
          language: uiLanguage || 'en',
        })
        if (res?.conversation_id) {
          setConversationId(res.conversation_id)
        }
        setMessages((prev) => [
          ...prev,
          createMessage(
            'assistant',
            res?.answer || t('assistant.emptyAnswerFallback'),
            Array.isArray(res?.sources) ? res.sources : [],
          ),
        ])
      } catch (err) {
        const parsed = parseApiError(err, 'assistant.errorFallback')
        setErrorMessage(parsed.message)
      } finally {
        setIsLoading(false)
      }
    },
    [conversationId, isAuthenticated, isLoading, t, uiLanguage],
  )

  const handleSourceClick = useCallback(() => {
    setIsOpen(false)
  }, [])

  return (
    <div className="pointer-events-auto">
      {isOpen && (
        <AssistantChatWindow
          messages={resolvedMessages}
          inputValue={inputValue}
          onInputChange={setInputValue}
          onSendMessage={handleSendMessage}
          onClearConversation={handleClearConversation}
          onMinimize={handleMinimize}
          onClose={handleClose}
          onSourceClick={handleSourceClick}
          isLoading={isLoading}
          errorMessage={errorMessage}
          inputRef={inputRef}
        />
      )}

      {/* Floating Launcher Button */}
      <button
        id="meeting-assistant-toggle"
        type="button"
        onClick={handleToggleOpen}
        aria-expanded={isOpen}
        aria-label={isOpen ? t('assistant.minimizeButton') : t('assistant.launcherAria')}
        title={t('assistant.windowTitle')}
        className="group fixed bottom-5 end-4 z-40 flex h-14 w-14 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 via-violet-500 to-cyan-500 text-white shadow-xl shadow-indigo-500/40 ring-2 ring-cyan-300/40 transition-all duration-200 hover:-translate-y-0.5 hover:scale-105 hover:shadow-cyan-500/45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#060918] sm:bottom-6 sm:end-6"
      >
        <span
          className="pointer-events-none absolute inset-0 rounded-full bg-cyan-400/25 animate-ping"
          style={{ animationDuration: '2.6s' }}
          aria-hidden="true"
        />
        <span
          className="relative flex h-12 w-12 items-center justify-center rounded-full bg-[#090F24]/35 backdrop-blur-xs"
          aria-hidden="true"
        >
          {isOpen ? (
            <MessageSquare className="h-6 w-6 text-cyan-100" />
          ) : (
            <Bot className="h-6 w-6 text-white" />
          )}
          <Sparkles className="absolute -end-0.5 -top-0.5 h-3.5 w-3.5 text-cyan-200" />
        </span>
      </button>
    </div>
  )
}
