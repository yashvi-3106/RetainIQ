import { MessageSquare, User, Bot, ShieldAlert } from 'lucide-react'

function formatTimestamp(ts) {
  if (!ts) return '—'
  const date = new Date(ts)
  return Number.isNaN(date.getTime()) ? String(ts) : date.toLocaleString()
}

export function ConversationTimeline({ conversations, emptyMessage = 'No conversations recorded yet.' }) {
  if (!conversations || conversations.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/30 p-6 text-center text-sm text-slate-400">
        {emptyMessage}
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {conversations.map((conv) => (
        <article
          key={conv.id}
          className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
            <div className="flex items-center gap-2.5">
              <MessageSquare className="h-4 w-4 text-indigo-400" />
              <h3 className="text-sm font-semibold text-white">{conv.subject}</h3>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full bg-slate-800 px-2.5 py-0.5 font-medium capitalize text-slate-300">
                {conv.channel?.replace('_', ' ')}
              </span>
              <span className="rounded-full border border-slate-700 px-2.5 py-0.5 capitalize text-slate-300">
                {conv.status}
              </span>
              <span className="text-slate-500">{formatTimestamp(conv.created_at)}</span>
            </div>
          </div>

          <div className="mt-4 space-y-3">
            {(conv.messages || []).map((msg, idx) => {
              const isCustomer = msg.sender === 'customer'
              const isSystem = msg.sender === 'system'
              return (
                <div
                  key={`${conv.id}-msg-${idx}`}
                  className={`flex gap-3 rounded-xl border p-3.5 text-sm ${
                    isCustomer
                      ? 'border-indigo-500/20 bg-indigo-500/5'
                      : isSystem
                        ? 'border-amber-500/20 bg-amber-500/5'
                        : 'border-slate-800 bg-slate-950/60'
                  }`}
                >
                  <div className="mt-0.5 shrink-0">
                    {isCustomer ? (
                      <User className="h-4 w-4 text-indigo-300" />
                    ) : isSystem ? (
                      <ShieldAlert className="h-4 w-4 text-amber-300" />
                    ) : (
                      <Bot className="h-4 w-4 text-emerald-300" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2 text-xs text-slate-400">
                      <span className="font-semibold capitalize text-slate-200">{msg.sender}</span>
                      <span>{formatTimestamp(msg.timestamp)}</span>
                    </div>
                    <p className="mt-1 whitespace-pre-wrap leading-relaxed text-slate-200">
                      {msg.content}
                    </p>
                  </div>
                </div>
              )
            })}
          </div>
        </article>
      ))}
    </div>
  )
}
