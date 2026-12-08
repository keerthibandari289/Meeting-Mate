import { Bot, User } from 'lucide-react'
import { FormattedContent } from '../common/FormattedContent'
import { AssistantSources } from './AssistantSources'

export function AssistantMessage({ message, onSourceClick }) {
  const isUser = message?.role === 'user'

  return (
    <div className={`flex items-start gap-2.5 ${isUser ? 'justify-end' : 'justify-start'}`}>
      {!isUser && (
        <div
          className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-cyan-400/35 bg-gradient-to-br from-indigo-500/30 via-violet-500/25 to-cyan-500/30 text-cyan-200 shadow-sm shadow-cyan-500/20"
          aria-hidden="true"
        >
          <Bot className="h-4 w-4" />
        </div>
      )}

      <div
        className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
          isUser
            ? 'rounded-ee-md bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 text-white shadow-md shadow-indigo-500/25'
            : 'rounded-es-md border border-white/10 bg-[#0D1530]/95 text-slate-100 shadow-inner'
        }`}
      >
        {isUser ? (
          <p dir="auto" className="whitespace-pre-line break-words">
            {message?.content}
          </p>
        ) : (
          <FormattedContent content={message?.content} size="sm" />
        )}
        {!isUser && <AssistantSources sources={message?.sources} onSourceClick={onSourceClick} />}
      </div>

      {isUser && (
        <div
          className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-indigo-400/35 bg-indigo-500/20 text-indigo-200"
          aria-hidden="true"
        >
          <User className="h-3.5 w-3.5" />
        </div>
      )}
    </div>
  )
}
