import { useEffect, useState } from 'react'
import { AlertTriangle, Bot, Sparkles, Terminal } from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { RecommendationPanel } from '../components/RecommendationPanel'
import { PriorityBadge, SentimentBadge } from '../components/StatusBadges'
import { ErrorBanner, PageHeader } from '../components/StateFeedback'

export function AiAnalysisPage() {
  const [customers, setCustomers] = useState([])
  const [tools, setTools] = useState([])
  const [activeTab, setActiveTab] = useState('message') // 'message' | 'agent'

  // Message Analyzer state
  const [selectedCustomerId, setSelectedCustomerId] = useState('')
  const [channel, setChannel] = useState('support_ticket')
  const [messageText, setMessageText] = useState('')
  const [analyzing, setAnalyzing] = useState(false)
  const [analysisResult, setAnalysisResult] = useState(null)
  const [analysisError, setAnalysisError] = useState(null)

  // Agent Runner state
  const [agentCustomerId, setAgentCustomerId] = useState('')
  const [agentGoal, setAgentGoal] = useState(
    'Analyze customer details, conversation history, churn risk, and relevant SLA policies, then recommend retention actions.',
  )
  const [runningAgent, setRunningAgent] = useState(false)
  const [agentResult, setAgentResult] = useState(null)
  const [agentError, setAgentError] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      retainiqApi.listCustomers({ limit: 100 }, controller.signal),
      retainiqApi.listAgentTools(controller.signal),
    ])
      .then(([custRes, toolRes]) => {
        const items = custRes.items || []
        setCustomers(items)
        if (items[0]?.id) {
          setSelectedCustomerId(items[0].id)
          setAgentCustomerId(items[0].id)
        }
        setTools(toolRes || [])
      })
      .catch(() => {})
    return () => controller.abort()
  }, [])

  const selectedCustomer = customers.find((c) => c.id === selectedCustomerId)

  const handleAnalyzeMessage = async (e) => {
    e.preventDefault()
    setAnalyzing(true)
    setAnalysisError(null)
    try {
      const res = await retainiqApi.analyzeMessage({
        message: messageText.trim(),
        customer_name: selectedCustomer?.name || null,
        channel,
      })
      setAnalysisResult(res)
    } catch (err) {
      setAnalysisError(err)
    } finally {
      setAnalyzing(false)
    }
  }

  const handleRunAgent = async (e) => {
    e.preventDefault()
    if (!agentCustomerId) return
    setRunningAgent(true)
    setAgentError(null)
    try {
      const res = await retainiqApi.runAgent({
        customer_id: agentCustomerId,
        goal: agentGoal.trim(),
      })
      setAgentResult(res)
    } catch (err) {
      setAgentError(err)
    } finally {
      setRunningAgent(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Analysis & Retention Agent"
        description="Analyze customer messages with Gemini structured output or run the controlled tool-calling retention agent."
        actions={
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs">
            <button
              type="button"
              onClick={() => setActiveTab('message')}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                activeTab === 'message' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              Message Signal Analyzer
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('agent')}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                activeTab === 'agent' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              Controlled AI Agent
            </button>
          </div>
        }
      />

      {activeTab === 'message' ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <form
            onSubmit={handleAnalyzeMessage}
            className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Sparkles className="h-4 w-4 text-indigo-400" />
              Analyze Customer Message
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs text-slate-300">Link to Customer (optional)</label>
                <select
                  value={selectedCustomerId}
                  onChange={(e) => setSelectedCustomerId(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="">None (Ad-hoc analysis)</option>
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-300">Channel</label>
                <select
                  value={channel}
                  onChange={(e) => setChannel(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="support_ticket">Support Ticket</option>
                  <option value="email">Email</option>
                  <option value="chat">Live Chat</option>
                  <option value="call_transcript">Call Transcript</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs text-slate-300">Customer Message *</label>
              <textarea
                rows={6}
                required
                value={messageText}
                onChange={(e) => setMessageText(e.target.value)}
                placeholder="Paste a customer message, ticket note, or transcript..."
                className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <ErrorBanner error={analysisError} />

            <button
              type="submit"
              disabled={analyzing}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {analyzing ? 'Analyzing with Gemini...' : 'Run Signal Analysis'}
            </button>
          </form>

          <div className="space-y-4">
            {analysisResult ? (
              <>
                <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                    <div className="flex items-center gap-2">
                      <SentimentBadge sentiment={analysisResult.sentiment} />
                      <PriorityBadge priority={analysisResult.urgency} />
                    </div>
                    <span className="text-xs text-slate-400">Model: {analysisResult.model}</span>
                  </div>

                  <div>
                    <p className="text-xs uppercase tracking-wider text-slate-500">Primary Intent</p>
                    <p className="mt-1 text-sm font-semibold text-white">{analysisResult.intent}</p>
                  </div>

                  <div>
                    <p className="text-xs uppercase tracking-wider text-slate-500">Main Issue</p>
                    <p className="mt-1 text-sm text-slate-200">{analysisResult.main_issue}</p>
                  </div>

                  <div>
                    <p className="text-xs uppercase tracking-wider text-slate-500">Summary</p>
                    <p className="mt-1 text-sm text-slate-300">{analysisResult.summary}</p>
                  </div>

                  <div>
                    <p className="text-xs uppercase tracking-wider text-slate-500">
                      Detected Churn Indicators ({analysisResult.churn_indicators?.length || 0})
                    </p>
                    {analysisResult.churn_indicators?.length > 0 ? (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {analysisResult.churn_indicators.map((ind, idx) => (
                          <span
                            key={`${idx}-${ind}`}
                            className="inline-flex items-center gap-1 rounded-full border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-xs text-rose-200"
                          >
                            <AlertTriangle className="h-3 w-3 text-rose-400" />
                            {ind}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-1 text-xs text-slate-400">No churn indicators detected.</p>
                    )}
                  </div>
                </div>

                <RecommendationPanel
                  title="Recommended Actions"
                  recommendations={analysisResult.recommended_actions}
                  customerId={selectedCustomerId || null}
                  defaultSummary={analysisResult.summary}
                />
              </>
            ) : (
              <div className="flex h-full min-h-[300px] items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/30 p-8 text-center text-sm text-slate-400">
                Submit a customer message to inspect structured Gemini sentiment, intent, churn
                indicators, urgency, and actionable recommendations.
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-3">
            <form
              onSubmit={handleRunAgent}
              className="lg:col-span-2 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-white">
                <Bot className="h-4 w-4 text-indigo-400" />
                Execute Controlled AI Agent Workflow
              </div>

              <div>
                <label className="block text-xs text-slate-300">Target Customer *</label>
                <select
                  required
                  value={agentCustomerId}
                  onChange={(e) => setAgentCustomerId(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  {customers.length === 0 ? (
                    <option value="">Create a customer first</option>
                  ) : (
                    customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.email})
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div>
                <label className="block text-xs text-slate-300">Retention Goal *</label>
                <textarea
                  rows={4}
                  required
                  value={agentGoal}
                  onChange={(e) => setAgentGoal(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>

              <ErrorBanner error={agentError} />

              <button
                type="submit"
                disabled={runningAgent || !agentCustomerId}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                <Bot className="h-3.5 w-3.5" />
                {runningAgent ? 'Executing Tool Loop...' : 'Run Retention Agent'}
              </button>
            </form>

            <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="flex items-center gap-2 border-b border-slate-800 pb-3 text-sm font-semibold text-white">
                <Terminal className="h-4 w-4 text-indigo-400" />
                Allow-Listed Backend Tools ({tools.length})
              </div>
              <ul className="mt-3 space-y-2.5 text-xs">
                {tools.map((tool) => (
                  <li
                    key={tool.name}
                    className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5"
                  >
                    <p className="font-mono font-semibold text-indigo-300">{tool.name}()</p>
                    <p className="mt-1 text-slate-400">{tool.description}</p>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          {agentResult ? (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3 text-xs">
                  <span className="font-semibold text-emerald-300">
                    Status: {agentResult.status} · Steps: {agentResult.steps_executed}
                  </span>
                  <span className="text-slate-400">Run ID: {agentResult.run_id}</span>
                </div>
                <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-200">
                  {agentResult.final_response}
                </p>
                {agentResult.created_ticket_ids?.length > 0 ? (
                  <p className="text-xs text-amber-300">
                    Drafted {agentResult.created_ticket_ids.length} pending_approval ticket(s) —
                    review them in Support Tickets or Pending Approvals.
                  </p>
                ) : null}
              </div>

              <RecommendationPanel
                title="Agent Recommendations"
                recommendations={agentResult.recommendations}
                documentNames={agentResult.document_names}
                customerId={agentResult.customer_id}
                runId={agentResult.run_id}
                defaultSummary={agentResult.final_response}
              />

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <h3 className="text-sm font-semibold text-white">
                  Tool Execution Trace ({agentResult.tool_trace?.length || 0})
                </h3>
                <div className="mt-3 space-y-2.5">
                  {(agentResult.tool_trace || []).map((trace, idx) => (
                    <div
                      key={`${trace.step}-${trace.tool_name}-${idx}`}
                      className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-indigo-300">
                          Step {trace.step}: {trace.tool_name}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 font-medium ${
                            trace.status === 'success'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : 'bg-rose-500/15 text-rose-300'
                          }`}
                        >
                          {trace.status} · {trace.duration_ms}ms
                        </span>
                      </div>
                      <pre className="mt-2 overflow-x-auto text-[11px] text-slate-400">
                        {JSON.stringify(trace.arguments)}
                      </pre>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  )
}
