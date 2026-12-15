import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Bot,
  Calculator,
  Info,
  MessageSquarePlus,
  RefreshCw,
} from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { useAsyncData } from '../hooks/useAsyncData'
import { ConversationTimeline } from '../components/ConversationTimeline'
import { RecommendationPanel } from '../components/RecommendationPanel'
import {
  ApprovalStatusBadge,
  CustomerStatusBadge,
  PriorityBadge,
  RiskBadge,
  SentimentBadge,
  TicketStatusBadge,
} from '../components/StatusBadges'
import { ErrorBanner, LoadingState, PageHeader } from '../components/StateFeedback'

export function CustomerDetailsPage() {
  const { customerId } = useParams()
  const [recalculating, setRecalculating] = useState(false)

  const [convForm, setConvForm] = useState({
    channel: 'support_ticket',
    subject: '',
    content: '',
  })
  const [postingConv, setPostingConv] = useState(false)
  const [agentGoal, setAgentGoal] = useState(
    'Review customer history, churn risk, and knowledge base policies, then prepare retention recommendations.',
  )
  const [runningAgent, setRunningAgent] = useState(false)
  const [actionError, setActionError] = useState('')

  const fetchAll = useCallback(
    async (signal) => {
      const [custRes, riskRes, convRes, ticketRes, approvalRes, runsRes] = await Promise.all([
        retainiqApi.getCustomer(customerId, signal),
        retainiqApi.getCustomerRisk(customerId, signal),
        retainiqApi.listCustomerConversations(customerId, { limit: 20 }, signal),
        retainiqApi.listTickets({ customer_id: customerId, limit: 10 }, signal),
        retainiqApi.listApprovals({ customer_id: customerId, limit: 10 }, signal),
        retainiqApi.listCustomerAgentRuns(customerId, signal),
      ])
      return {
        customer: custRes,
        risk: riskRes,
        conversations: convRes.items || [],
        tickets: ticketRes.items || [],
        approvals: approvalRes.items || [],
        agentRuns: runsRes.items || [],
      }
    },
    [customerId],
  )

  const { data: bundle, setData: setBundle, loading, error, reload: loadAll } = useAsyncData(fetchAll)
  const customer = bundle?.customer || null
  const risk = bundle?.risk || null
  const conversations = bundle?.conversations || []
  const tickets = bundle?.tickets || []
  const approvals = bundle?.approvals || []
  const agentRuns = bundle?.agentRuns || []

  const handleRecalculate = async () => {
    setRecalculating(true)
    setActionError('')
    try {
      const updated = await retainiqApi.recalculateCustomerRisk(customerId, false)
      setBundle((prev) => (prev ? { ...prev, risk: updated } : prev))
      await loadAll()
    } catch (err) {
      setActionError(err.message || 'Failed to recalculate risk.')
    } finally {
      setRecalculating(false)
    }
  }

  const handleCreateConversation = async (e) => {
    e.preventDefault()
    setPostingConv(true)
    setActionError('')
    try {
      await retainiqApi.createConversation({
        customer_id: customerId,
        channel: convForm.channel,
        subject: convForm.subject.trim(),
        messages: [{ sender: 'customer', content: convForm.content.trim() }],
      })
      setConvForm({ channel: 'support_ticket', subject: '', content: '' })
      await loadAll()
    } catch (err) {
      setActionError(err.message || 'Failed to record conversation.')
    } finally {
      setPostingConv(false)
    }
  }

  const handleRunAgent = async (e) => {
    e.preventDefault()
    setRunningAgent(true)
    setActionError('')
    try {
      await retainiqApi.runAgent({
        customer_id: customerId,
        conversation_id: conversations[0]?.id || null,
        goal: agentGoal.trim(),
      })
      await loadAll()
    } catch (err) {
      setActionError(err.message || 'AI agent run failed.')
    } finally {
      setRunningAgent(false)
    }
  }

  if (loading && !customer) {
    return <LoadingState message="Loading customer intelligence profile..." />
  }

  if (error && !customer) {
    return (
      <div className="space-y-4">
        <Link
          to="/customers"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-300 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Customers
        </Link>
        <ErrorBanner error={error} onRetry={() => loadAll()} />
      </div>
    )
  }

  const latestAgentRun = agentRuns[0] || customer?.latest_agent_run || null
  const latestRecommendations =
    latestAgentRun?.recommendations?.length
      ? latestAgentRun.recommendations
      : risk?.recent_conversations?.[0]?.recommended_actions || []

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/customers"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-300 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Customers
        </Link>
      </div>

      <PageHeader
        title={customer.name}
        description={`${customer.company ? `${customer.company} · ` : ''}${customer.email} · Plan: ${customer.plan_tier} ($${Number(customer.mrr || 0).toLocaleString()}/mo)`}
        actions={
          <div className="flex items-center gap-2.5">
            <CustomerStatusBadge status={customer.status} />
            {risk ? <RiskBadge level={risk.risk_level} score={risk.score} /> : null}
            <button
              type="button"
              onClick={handleRecalculate}
              disabled={recalculating}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${recalculating ? 'animate-spin' : ''}`} />
              {recalculating ? 'Recalculating...' : 'Recalculate Risk'}
            </button>
          </div>
        }
      />

      {actionError ? <ErrorBanner error={actionError} /> : null}

      {/* Explainable Churn Risk Breakdown */}
      {risk ? (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <Calculator className="h-4 w-4 text-indigo-400" />
              <h2 className="text-base font-semibold text-white">
                Explainable Churn Risk Assessment
              </h2>
            </div>
            <span className="text-xs text-slate-400">
              {risk.analyzed_conversations_count} analyzed conversation(s)
            </span>
          </div>

          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              style={{ width: `${risk.score}%` }}
              className={`h-full transition-all ${
                risk.risk_level === 'high'
                  ? 'bg-rose-500'
                  : risk.risk_level === 'medium'
                    ? 'bg-amber-400'
                    : 'bg-emerald-500'
              }`}
            />
          </div>

          <p className="text-sm leading-relaxed text-slate-200">{risk.explanation}</p>

          <div className="flex items-start gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5 text-xs text-slate-400">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-indigo-400" />
            <span>{risk.methodology_note}</span>
          </div>

          {risk.contributing_factors?.length > 0 ? (
            <div className="grid gap-3 md:grid-cols-2">
              {risk.contributing_factors.map((factor, idx) => (
                <div
                  key={`${factor.factor_key}-${idx}`}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-white">{factor.label}</span>
                    <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-xs font-semibold text-rose-300">
                      +{factor.weight} pts
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{factor.explanation}</p>
                </div>
              ))}
            </div>
          ) : null}

          {risk.recent_conversations?.length > 0 ? (
            <div className="pt-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Recent Analyzed Signals
              </h3>
              <div className="mt-2 grid gap-2.5 sm:grid-cols-2">
                {risk.recent_conversations.map((rc) => (
                  <div
                    key={rc.conversation_id}
                    className="rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <SentimentBadge sentiment={rc.sentiment} />
                      <RiskBadge level={rc.risk_level} score={rc.score} />
                    </div>
                    <p className="mt-2 font-medium text-slate-200">{rc.main_issue}</p>
                    <p className="mt-1 text-slate-400">
                      Intent: {rc.intent} · Urgency: {rc.urgency}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </section>
      ) : null}

      {/* AI Recommendations & Controlled Agent Runner */}
      <section className="grid gap-6 lg:grid-cols-2">
        <RecommendationPanel
          title="AI Retention Recommendations"
          recommendations={latestRecommendations}
          documentNames={latestAgentRun?.document_names || []}
          customerId={customerId}
          conversationId={conversations[0]?.id}
          runId={latestAgentRun?.run_id}
          defaultSummary={latestAgentRun?.final_response || risk?.explanation || ''}
          onTicketProposed={() => loadAll()}
        />

        <form
          onSubmit={handleRunAgent}
          className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3"
        >
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-indigo-400" />
            <h3 className="text-sm font-semibold text-white">Run Controlled Retention Agent</h3>
          </div>
          <p className="text-xs text-slate-400">
            Executes allow-listed tools (profile, history, RAG search, churn risk, pending ticket
            drafting). Sensitive actions never auto-execute.
          </p>
          <textarea
            rows={3}
            required
            value={agentGoal}
            onChange={(e) => setAgentGoal(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={runningAgent}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Bot className="h-3.5 w-3.5" />
            {runningAgent ? 'Running Agent...' : 'Run Agent'}
          </button>

          {latestAgentRun ? (
            <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
              <p className="font-semibold text-indigo-300">
                Latest Run ({latestAgentRun.status}, {latestAgentRun.tool_trace?.length || 0} tool
                calls)
              </p>
              <p className="mt-1 whitespace-pre-wrap text-slate-300">
                {latestAgentRun.final_response}
              </p>
            </div>
          ) : null}
        </form>
      </section>

      {/* Tickets & Approvals for this Customer */}
      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <h3 className="text-sm font-semibold text-white">Customer Tickets ({tickets.length})</h3>
            <Link to="/tickets" className="text-xs text-indigo-300 hover:underline">
              Tickets Page
            </Link>
          </div>
          {tickets.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">No tickets for this customer.</p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {tickets.map((t) => (
                <div
                  key={t.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs"
                >
                  <span className="truncate font-medium text-slate-200">{t.title}</span>
                  <div className="flex items-center gap-1.5">
                    <PriorityBadge priority={t.priority} />
                    <TicketStatusBadge status={t.status} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <h3 className="text-sm font-semibold text-white">
              Approval Requests ({approvals.length})
            </h3>
            <Link to="/approvals" className="text-xs text-indigo-300 hover:underline">
              Review Approvals
            </Link>
          </div>
          {approvals.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">
              No approval requests for this customer.
            </p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {approvals.map((a) => (
                <div
                  key={a.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-semibold uppercase text-indigo-300">
                      {a.action_type.replace('_', ' ')}
                    </p>
                    <p className="truncate text-slate-400">{a.reason}</p>
                  </div>
                  <ApprovalStatusBadge status={a.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Log Conversation + Timeline */}
      <section className="space-y-4">
        <form
          onSubmit={handleCreateConversation}
          className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3"
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <MessageSquarePlus className="h-4 w-4 text-indigo-400" />
            Record New Conversation (Auto-Recalculates Churn Risk)
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <select
              value={convForm.channel}
              onChange={(e) => setConvForm({ ...convForm, channel: e.target.value })}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              <option value="support_ticket">Support Ticket</option>
              <option value="email">Email</option>
              <option value="chat">Live Chat</option>
              <option value="call_transcript">Call Transcript</option>
            </select>
            <input
              type="text"
              required
              placeholder="Conversation subject..."
              value={convForm.subject}
              onChange={(e) => setConvForm({ ...convForm, subject: e.target.value })}
              className="sm:col-span-2 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <textarea
            rows={3}
            required
            placeholder="Paste customer message..."
            value={convForm.content}
            onChange={(e) => setConvForm({ ...convForm, content: e.target.value })}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={postingConv}
            className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {postingConv ? 'Recording & Analyzing...' : 'Save Conversation'}
          </button>
        </form>

        <div>
          <h2 className="mb-3 text-base font-semibold text-white">Conversation Timeline</h2>
          <ConversationTimeline conversations={conversations} />
        </div>
      </section>
    </div>
  )
}
