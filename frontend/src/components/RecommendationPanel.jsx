import { useState } from 'react'
import { CheckCircle2, FileText, Sparkles, TicketPlus } from 'lucide-react'
import { retainiqApi } from '../api/retainiq'

export function RecommendationPanel({
  title = 'AI Recommendations',
  recommendations = [],
  documentNames = [],
  customerId,
  conversationId,
  runId,
  defaultSummary = '',
  onTicketProposed,
}) {
  const [proposingIdx, setProposingIdx] = useState(null)
  const [proposedMsg, setProposedMsg] = useState('')
  const [errorMsg, setErrorMsg] = useState('')

  const handleProposeTicket = async (rec, idx) => {
    if (!customerId) return
    setProposingIdx(idx)
    setProposedMsg('')
    setErrorMsg('')
    try {
      const response = await retainiqApi.createTicketFromRecommendation({
        customer_id: customerId,
        conversation_id: conversationId || null,
        run_id: runId || null,
        title: rec.slice(0, 120),
        description: defaultSummary ? `${rec}\n\nContext:\n${defaultSummary}` : rec,
        priority: 'high',
        category: 'retention',
        reason: `Proposed from RetainIQ AI recommendation: ${rec.slice(0, 200)}`,
      })
      setProposedMsg(
        `Ticket "${response.ticket.title}" queued in pending_approval (Approval ID: ${response.approval_id}).`,
      )
      if (onTicketProposed) onTicketProposed(response)
    } catch (err) {
      setErrorMsg(err.message || 'Failed to propose support ticket.')
    } finally {
      setProposingIdx(null)
    }
  }

  return (
    <div className="rounded-2xl border border-indigo-500/25 bg-slate-900/70 p-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-indigo-400" />
          <h3 className="text-sm font-semibold text-white">{title}</h3>
        </div>
        {documentNames.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            {documentNames.map((name) => (
              <span
                key={name}
                className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 text-xs text-slate-300"
              >
                <FileText className="h-3 w-3 text-indigo-400" />
                {name}
              </span>
            ))}
          </div>
        ) : null}
      </div>

      {proposedMsg ? (
        <div className="mt-3 flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
          <span>{proposedMsg}</span>
        </div>
      ) : null}

      {errorMsg ? (
        <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
          {errorMsg}
        </div>
      ) : null}

      {recommendations.length === 0 ? (
        <p className="mt-3 text-xs text-slate-400">No specific recommendations generated yet.</p>
      ) : (
        <ul className="mt-3 space-y-2.5">
          {recommendations.map((rec, idx) => (
            <li
              key={`${idx}-${rec.slice(0, 20)}`}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-sm text-slate-200"
            >
              <span className="flex-1 leading-relaxed">{rec}</span>
              {customerId ? (
                <button
                  type="button"
                  onClick={() => handleProposeTicket(rec, idx)}
                  disabled={proposingIdx !== null}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-indigo-500/30 bg-indigo-500/15 px-2.5 py-1.5 text-xs font-medium text-indigo-200 transition hover:bg-indigo-500/25 disabled:opacity-50"
                >
                  <TicketPlus className="h-3.5 w-3.5" />
                  {proposingIdx === idx ? 'Queuing...' : 'Propose Ticket'}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
