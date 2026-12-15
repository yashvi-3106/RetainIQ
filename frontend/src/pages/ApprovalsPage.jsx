import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, KeyRound, ShieldCheck, X } from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { useAsyncData } from '../hooks/useAsyncData'
import { useAuth } from '../hooks/useAuth'
import { ApprovalStatusBadge } from '../components/StatusBadges'
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
} from '../components/StateFeedback'

export function ApprovalsPage() {
  const { employee, isAuthenticated, canApprove, openAuthModal } = useAuth()
  const [statusFilter, setStatusFilter] = useState('pending')

  const [notesById, setNotesById] = useState({})
  const [processingId, setProcessingId] = useState(null)
  const [actionError, setActionError] = useState(null)

  const fetchApprovals = useCallback(
    async (signal) => {
      const [appRes, custRes] = await Promise.all([
        retainiqApi.listApprovals(
          {
            status: statusFilter === 'all' ? undefined : statusFilter,
            limit: 50,
          },
          signal,
        ),
        retainiqApi.listCustomers({ limit: 100 }, signal),
      ])
      return {
        approvals: appRes.items || [],
        customers: Object.fromEntries((custRes.items || []).map((c) => [c.id, c])),
      }
    },
    [statusFilter],
  )

  const { data, loading, error, reload: loadApprovals } = useAsyncData(fetchApprovals)
  const approvals = data?.approvals || []
  const customers = data?.customers || {}

  const handleDecision = async (approvalId, decision) => {
    if (!isAuthenticated) {
      openAuthModal()
      return
    }
    setProcessingId(approvalId)
    setActionError(null)
    try {
      const notes = notesById[approvalId] || ''
      if (decision === 'approve') {
        await retainiqApi.approveAction(approvalId, notes)
      } else {
        await retainiqApi.rejectAction(approvalId, notes)
      }
      await loadApprovals()
    } catch (err) {
      setActionError(err)
    } finally {
      setProcessingId(null)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Pending Approvals"
        description="Human-in-the-loop review queue. Permitted ticket actions execute only after authorized employee approval."
        actions={
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-900 p-1 text-xs">
            {['pending', 'approved', 'rejected', 'all'].map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setStatusFilter(tab)}
                className={`rounded-lg px-3 py-1.5 font-medium capitalize transition ${
                  statusFilter === tab ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                {tab}
              </button>
            ))}
          </div>
        }
      />

      {!isAuthenticated ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
          <div className="flex items-center gap-2.5">
            <KeyRound className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              Sign in as an authorized employee (<code>retention_manager</code>,{' '}
              <code>support_lead</code>, or <code>admin</code>) to approve or reject actions.
            </span>
          </div>
          <button
            type="button"
            onClick={openAuthModal}
            className="rounded-lg bg-amber-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-amber-400"
          >
            Sign In
          </button>
        </div>
      ) : (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          <span>
            Signed in as <strong>{employee.name}</strong> ({employee.role})
            {!canApprove ? ' — Note: your role does not have approval permissions.' : ''}
          </span>
        </div>
      )}

      <ErrorBanner error={error || actionError} onRetry={() => loadApprovals()} />

      {loading ? (
        <LoadingState message="Loading approval queue..." />
      ) : approvals.length === 0 ? (
        <EmptyState
          title={`No ${statusFilter === 'all' ? '' : statusFilter} approvals`}
          description="When the AI agent or staff proposes a support ticket or escalation, it appears here for human review."
        />
      ) : (
        <div className="space-y-4">
          {approvals.map((item) => {
            const cust = customers[item.customer_id]
            const isPending = item.status === 'pending'
            const isProcessing = processingId === item.id
            return (
              <article
                key={item.id}
                className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-lg bg-indigo-500/15 px-2.5 py-0.5 text-xs font-semibold uppercase text-indigo-300">
                        {item.action_type.replace('_', ' ')}
                      </span>
                      <ApprovalStatusBadge status={item.status} />
                      <span className="rounded-full border border-slate-700 px-2.5 py-0.5 text-[11px] text-slate-300">
                        Execution: {item.execution_status}
                      </span>
                    </div>
                    <p className="mt-2 text-sm font-medium text-white">{item.reason}</p>
                    <p className="mt-1 text-xs text-slate-400">
                      Customer:{' '}
                      {cust ? (
                        <Link
                          to={`/customers/${cust.id}`}
                          className="text-indigo-300 hover:underline"
                        >
                          {cust.name}
                        </Link>
                      ) : (
                        item.customer_id
                      )}
                      {item.ticket_id ? ` · Ticket ID: ${item.ticket_id}` : ''}
                    </p>
                  </div>
                  <span className="text-xs text-slate-500">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                </div>

                {Object.keys(item.proposed_payload || {}).length > 0 ? (
                  <pre className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-300">
                    {JSON.stringify(item.proposed_payload, null, 2)}
                  </pre>
                ) : null}

                {item.execution_error ? (
                  <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                    Execution Error: {item.execution_error}
                  </div>
                ) : null}

                {item.reviewed_by ? (
                  <div className="text-xs text-slate-300">
                    Reviewed by{' '}
                    <strong>
                      {typeof item.reviewed_by === 'string'
                        ? item.reviewed_by
                        : `${item.reviewed_by.name} (${item.reviewed_by.role})`}
                    </strong>
                    {item.review_notes ? ` — "${item.review_notes}"` : ''}
                  </div>
                ) : null}

                {isPending ? (
                  <div className="flex flex-col gap-3 border-t border-slate-800/80 pt-3 sm:flex-row sm:items-center">
                    <input
                      type="text"
                      placeholder="Optional review notes..."
                      value={notesById[item.id] || ''}
                      onChange={(e) =>
                        setNotesById((prev) => ({ ...prev, [item.id]: e.target.value }))
                      }
                      className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                    />
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleDecision(item.id, 'approve')}
                        disabled={isProcessing}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" />
                        {isProcessing ? 'Working...' : 'Approve'}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDecision(item.id, 'reject')}
                        disabled={isProcessing}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  </div>
                ) : null}

                {item.audit_trail?.length > 0 ? (
                  <details className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2 text-xs">
                    <summary className="cursor-pointer font-medium text-slate-300">
                      Audit Trail ({item.audit_trail.length} event(s))
                    </summary>
                    <ul className="mt-2 space-y-1.5 border-t border-slate-800 pt-2">
                      {item.audit_trail.map((ev, idx) => (
                        <li key={`${ev.event}-${idx}`} className="text-slate-400">
                          <span className="font-semibold text-indigo-300">{ev.event}</span> ·{' '}
                          {ev.actor_name} — {ev.details}
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
