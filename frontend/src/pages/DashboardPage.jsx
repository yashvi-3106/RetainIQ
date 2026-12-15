import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckSquare,
  MessageSquareText,
  RefreshCw,
  Ticket,
  Users,
} from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { useAsyncData } from '../hooks/useAsyncData'
import {
  ApprovalStatusBadge,
  RiskBadge,
  TicketStatusBadge,
} from '../components/StatusBadges'
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatCard,
} from '../components/StateFeedback'

export function DashboardPage() {
  const fetchDashboard = useCallback(async (signal) => {
    const [
      customersRes,
      highRiskRes,
      mediumRiskRes,
      lowRiskRes,
      allAssessmentsRes,
      conversationsRes,
      ticketsRes,
      pendingApprovalsRes,
      docsRes,
    ] = await Promise.all([
      retainiqApi.listCustomers({ limit: 100 }, signal),
      retainiqApi.listRiskAssessments({ risk_level: 'high', limit: 10 }, signal),
      retainiqApi.listRiskAssessments({ risk_level: 'medium', limit: 1 }, signal),
      retainiqApi.listRiskAssessments({ risk_level: 'low', limit: 1 }, signal),
      retainiqApi.listRiskAssessments({ limit: 100 }, signal),
      retainiqApi.listConversations({ limit: 5 }, signal),
      retainiqApi.listTickets({ limit: 5 }, signal),
      retainiqApi.listApprovals({ status: 'pending', limit: 5 }, signal),
      retainiqApi.listDocuments(signal),
    ])

    const customers = customersRes.items || []
    const totalMrr = customers.reduce((sum, item) => sum + (Number(item.mrr) || 0), 0)
    const highRiskIds = new Set((highRiskRes.items || []).map((a) => a.customer_id))
    const atRiskMrr = customers
      .filter((c) => highRiskIds.has(c.id))
      .reduce((sum, c) => sum + (Number(c.mrr) || 0), 0)

    return {
      totalCustomers: customersRes.total ?? customers.length,
      totalMrr,
      atRiskMrr,
      highRiskCount: highRiskRes.total ?? 0,
      mediumRiskCount: mediumRiskRes.total ?? 0,
      lowRiskCount: lowRiskRes.total ?? 0,
      watchlist: (allAssessmentsRes.items || []).slice(0, 6),
      totalConversations: conversationsRes.total ?? 0,
      recentConversations: conversationsRes.items || [],
      totalTickets: ticketsRes.total ?? 0,
      recentTickets: ticketsRes.items || [],
      pendingApprovalCount: pendingApprovalsRes.total ?? 0,
      pendingApprovals: pendingApprovalsRes.items || [],
      documentCount: docsRes.total ?? 0,
    }
  }, [])

  const { data, loading, error, reload: loadDashboard } = useAsyncData(fetchDashboard)

  const totalAssessed = data
    ? data.highRiskCount + data.mediumRiskCount + data.lowRiskCount
    : 0
  const assessedDenom = Math.max(1, data?.totalCustomers || totalAssessed)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Retention Dashboard"
        description="Live customer signals, explainable heuristic risk distribution, and pending human approvals."
        actions={
          <button
            type="button"
            onClick={() => loadDashboard()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        }
      />

      <ErrorBanner error={error} onRetry={() => loadDashboard()} />

      {loading && !data ? (
        <LoadingState message="Loading live RetainIQ analytics from FastAPI..." />
      ) : data ? (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Total Customers"
              value={data.totalCustomers}
              subtitle={`$${data.totalMrr.toLocaleString()} total tracked MRR`}
              icon={Users}
              accent="indigo"
            />
            <StatCard
              label="High-Risk Accounts"
              value={data.highRiskCount}
              subtitle={`$${data.atRiskMrr.toLocaleString()} MRR in high risk (61–100)`}
              icon={AlertTriangle}
              accent="rose"
            />
            <StatCard
              label="Pending Approvals"
              value={data.pendingApprovalCount}
              subtitle={`${data.totalTickets} total support tickets`}
              icon={CheckSquare}
              accent="amber"
            />
            <StatCard
              label="Conversations & KB"
              value={data.totalConversations}
              subtitle={`${data.documentCount} indexed knowledge doc(s)`}
              icon={MessageSquareText}
              accent="emerald"
            />
          </section>

          {/* Risk Distribution */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Customer Churn Risk Distribution
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  Rule-based heuristic index (0–100) from live MongoDB assessments — not a
                  statistically calibrated churn probability.
                </p>
              </div>
              <Link
                to="/customers"
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-300 hover:text-indigo-200"
              >
                Manage Customers <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {data.totalCustomers === 0 ? (
              <div className="mt-4">
                <EmptyState
                  title="No customers in database yet"
                  description="Add your first customer and record a conversation to see live risk analytics."
                  action={
                    <Link
                      to="/customers"
                      className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
                    >
                      Add Customer
                    </Link>
                  }
                />
              </div>
            ) : (
              <div className="mt-5 space-y-4">
                <div className="flex h-3 overflow-hidden rounded-full bg-slate-800">
                  <div
                    style={{ width: `${(data.highRiskCount / assessedDenom) * 100}%` }}
                    className="bg-rose-500 transition-all"
                    title={`High risk: ${data.highRiskCount}`}
                  />
                  <div
                    style={{ width: `${(data.mediumRiskCount / assessedDenom) * 100}%` }}
                    className="bg-amber-400 transition-all"
                    title={`Medium risk: ${data.mediumRiskCount}`}
                  />
                  <div
                    style={{ width: `${(data.lowRiskCount / assessedDenom) * 100}%` }}
                    className="bg-emerald-500 transition-all"
                    title={`Low risk: ${data.lowRiskCount}`}
                  />
                </div>

                <div className="grid gap-3 text-xs sm:grid-cols-3">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                    <span className="text-rose-300 font-semibold">High Risk (61–100)</span>
                    <p className="mt-1 text-lg font-bold text-white">{data.highRiskCount}</p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                    <span className="text-amber-300 font-semibold">Medium Risk (31–60)</span>
                    <p className="mt-1 text-lg font-bold text-white">{data.mediumRiskCount}</p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                    <span className="text-emerald-300 font-semibold">Low Risk (0–30)</span>
                    <p className="mt-1 text-lg font-bold text-white">{data.lowRiskCount}</p>
                  </div>
                </div>
              </div>
            )}
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            {/* Risk Watchlist */}
            <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                <h2 className="text-sm font-semibold text-white">Risk Watchlist</h2>
                <Link to="/customers" className="text-xs text-indigo-300 hover:underline">
                  View all
                </Link>
              </div>
              {data.watchlist.length === 0 ? (
                <p className="py-8 text-center text-xs text-slate-400">
                  No customer risk assessments recorded yet.
                </p>
              ) : (
                <div className="mt-3 divide-y divide-slate-800/80">
                  {data.watchlist.map((item) => (
                    <Link
                      key={item.customer_id}
                      to={`/customers/${item.customer_id}`}
                      className="flex items-center justify-between gap-3 py-3 transition hover:bg-slate-800/30 rounded-lg px-2"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-white">
                          {item.customer_name}
                        </p>
                        <p className="truncate text-xs text-slate-400">
                          {item.company || item.customer_email}
                        </p>
                      </div>
                      <RiskBadge level={item.risk_level} score={item.score} />
                    </Link>
                  ))}
                </div>
              )}
            </div>

            {/* Pending Approvals & Recent Tickets */}
            <div className="space-y-6">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                  <h2 className="text-sm font-semibold text-white">Pending Approvals Queue</h2>
                  <Link to="/approvals" className="text-xs text-indigo-300 hover:underline">
                    Review Queue
                  </Link>
                </div>
                {data.pendingApprovals.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-400">
                    No pending approvals waiting for human review.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2.5">
                    {data.pendingApprovals.map((app) => (
                      <Link
                        key={app.id}
                        to="/approvals"
                        className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3 hover:border-indigo-500/40"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-xs font-semibold uppercase tracking-wide text-indigo-300">
                            {app.action_type.replace('_', ' ')}
                          </p>
                          <p className="mt-0.5 truncate text-xs text-slate-300">{app.reason}</p>
                        </div>
                        <ApprovalStatusBadge status={app.status} />
                      </Link>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
                  <h2 className="text-sm font-semibold text-white">Recent Support Tickets</h2>
                  <Link to="/tickets" className="text-xs text-indigo-300 hover:underline">
                    All Tickets
                  </Link>
                </div>
                {data.recentTickets.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-400">
                    No support tickets created yet.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2.5">
                    {data.recentTickets.map((t) => (
                      <Link
                        key={t.id}
                        to="/tickets"
                        className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3 hover:border-slate-700"
                      >
                        <div className="min-w-0 flex items-center gap-2">
                          <Ticket className="h-4 w-4 shrink-0 text-slate-400" />
                          <span className="truncate text-xs font-medium text-slate-200">
                            {t.title}
                          </span>
                        </div>
                        <TicketStatusBadge status={t.status} />
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </section>

          <section className="grid gap-4 sm:grid-cols-3">
            <Link
              to="/ai-analysis"
              className="flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/40 p-4 text-sm font-medium text-slate-200 transition hover:border-indigo-500/40 hover:bg-slate-900"
            >
              <span>Run Gemini Message Analysis & Agent</span>
              <ArrowRight className="h-4 w-4 text-indigo-400" />
            </Link>
            <Link
              to="/knowledge"
              className="flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/40 p-4 text-sm font-medium text-slate-200 transition hover:border-indigo-500/40 hover:bg-slate-900"
            >
              <span className="inline-flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-indigo-400" />
                Manage Knowledge Base ({data.documentCount})
              </span>
              <ArrowRight className="h-4 w-4 text-indigo-400" />
            </Link>
            <Link
              to="/conversations"
              className="flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/40 p-4 text-sm font-medium text-slate-200 transition hover:border-indigo-500/40 hover:bg-slate-900"
            >
              <span>Log New Customer Conversation</span>
              <ArrowRight className="h-4 w-4 text-indigo-400" />
            </Link>
          </section>
        </>
      ) : null}
    </div>
  )
}
