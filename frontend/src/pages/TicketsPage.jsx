import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, ShieldAlert, Ticket, X } from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { useAsyncData } from '../hooks/useAsyncData'
import { useAuth } from '../hooks/useAuth'
import { PriorityBadge, TicketStatusBadge } from '../components/StatusBadges'
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
} from '../components/StateFeedback'

export function TicketsPage() {
  const { isAuthenticated, openAuthModal } = useAuth()

  const [statusFilter, setStatusFilter] = useState('')
  const [priorityFilter, setPriorityFilter] = useState('')
  const [selectedTicket, setSelectedTicket] = useState(null)

  const [showPropose, setShowPropose] = useState(false)
  const [form, setForm] = useState({
    customer_id: '',
    title: '',
    description: '',
    priority: 'high',
    category: 'retention',
    reason: '',
  })
  const [submitting, setSubmitting] = useState(false)
  const [actionError, setActionError] = useState(null)

  const fetchTicketsAndCustomers = useCallback(
    async (signal) => {
      const [ticketRes, custRes] = await Promise.all([
        retainiqApi.listTickets(
          {
            status: statusFilter || undefined,
            priority: priorityFilter || undefined,
            limit: 50,
          },
          signal,
        ),
        retainiqApi.listCustomers({ limit: 100 }, signal),
      ])
      return {
        tickets: ticketRes.items || [],
        customers: custRes.items || [],
      }
    },
    [statusFilter, priorityFilter],
  )

  const { data, loading, error, reload: loadData } = useAsyncData(fetchTicketsAndCustomers)
  const tickets = data?.tickets || []
  const customers = data?.customers || []
  const effectiveCustomerId = form.customer_id || customers[0]?.id || ''

  const customerMap = Object.fromEntries(customers.map((c) => [c.id, c]))

  const handlePropose = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    setActionError(null)
    try {
      await retainiqApi.createTicketFromRecommendation({
        customer_id: effectiveCustomerId,
        title: form.title.trim(),
        description: form.description.trim(),
        priority: form.priority,
        category: form.category.trim() || 'retention',
        reason: form.reason.trim(),
      })
      setShowPropose(false)
      setForm((prev) => ({ ...prev, title: '', description: '', reason: '' }))
      loadData()
    } catch (err) {
      setActionError(err)
    } finally {
      setSubmitting(false)
    }
  }

  const handleStatusUpdate = async (ticketId, nextStatus) => {
    if (!isAuthenticated) {
      openAuthModal()
      return
    }
    setActionError(null)
    try {
      const updated = await retainiqApi.updateTicket(ticketId, { status: nextStatus })
      setSelectedTicket(updated)
      loadData()
    } catch (err) {
      setActionError(err)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Support Tickets"
        description="Track AI-proposed and active support tickets. Draft tickets remain in pending_approval until reviewed."
        actions={
          <button
            type="button"
            onClick={() => setShowPropose((prev) => !prev)}
            disabled={customers.length === 0}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {showPropose ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
            {showPropose ? 'Close' : 'Propose Ticket'}
          </button>
        }
      />

      {showPropose ? (
        <form
          onSubmit={handlePropose}
          className="rounded-2xl border border-indigo-500/30 bg-slate-900/80 p-5 space-y-4"
        >
          <h2 className="text-sm font-semibold text-white">
            Propose Support Ticket (Queued as Pending Approval)
          </h2>

          <div className="grid gap-3 sm:grid-cols-3">
            <select
              required
              value={effectiveCustomerId}
              onChange={(e) => setForm({ ...form, customer_id: e.target.value })}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              value={form.priority}
              onChange={(e) => setForm({ ...form, priority: e.target.value })}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="low">Low Priority</option>
              <option value="medium">Medium Priority</option>
              <option value="high">High Priority</option>
              <option value="urgent">Urgent</option>
            </select>
            <input
              type="text"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              placeholder="Category (e.g. retention)"
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>

          <input
            type="text"
            required
            placeholder="Ticket title..."
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <textarea
            rows={3}
            required
            placeholder="Ticket description..."
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <input
            type="text"
            required
            placeholder="Reason / justification for human approval..."
            value={form.reason}
            onChange={(e) => setForm({ ...form, reason: e.target.value })}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowPropose(false)}
              className="rounded-lg border border-slate-700 px-3.5 py-2 text-xs text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {submitting ? 'Submitting...' : 'Submit for Approval'}
            </button>
          </div>
        </form>
      ) : null}

      <div className="grid gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-2">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="">All Ticket Statuses</option>
          <option value="pending_approval">Pending Approval</option>
          <option value="open">Open</option>
          <option value="in_progress">In Progress</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
          <option value="rejected">Rejected</option>
        </select>

        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="">All Priorities</option>
          <option value="urgent">Urgent</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
      </div>

      <ErrorBanner error={error || actionError} onRetry={() => loadData()} />

      {loading ? (
        <LoadingState message="Loading support tickets..." />
      ) : tickets.length === 0 ? (
        <EmptyState
          title="No support tickets found"
          description="Proposed tickets from AI recommendations or manual drafts appear here."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2 space-y-3">
            {tickets.map((t) => {
              const cust = customerMap[t.customer_id]
              const isSelected = selectedTicket?.id === t.id
              return (
                <article
                  key={t.id}
                  onClick={() => setSelectedTicket(t)}
                  className={`cursor-pointer rounded-2xl border p-4 transition ${
                    isSelected
                      ? 'border-indigo-500/50 bg-slate-900'
                      : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Ticket className="h-4 w-4 text-indigo-400" />
                      <h3 className="text-sm font-semibold text-white">{t.title}</h3>
                    </div>
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={t.priority} />
                      <TicketStatusBadge status={t.status} />
                    </div>
                  </div>
                  <p className="mt-2 line-clamp-2 text-xs text-slate-300">{t.description}</p>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                    <span>
                      Customer:{' '}
                      {cust ? (
                        <Link
                          to={`/customers/${cust.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="text-indigo-300 hover:underline"
                        >
                          {cust.name}
                        </Link>
                      ) : (
                        t.customer_id
                      )}
                    </span>
                    <span>Source: {t.source}</span>
                  </div>
                </article>
              )
            })}
          </div>

          <aside className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 h-fit">
            {selectedTicket ? (
              <div className="space-y-4">
                <div className="border-b border-slate-800 pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <TicketStatusBadge status={selectedTicket.status} />
                    <PriorityBadge priority={selectedTicket.priority} />
                  </div>
                  <h3 className="mt-2 text-base font-semibold text-white">
                    {selectedTicket.title}
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-300">
                    {selectedTicket.description}
                  </p>
                </div>

                {selectedTicket.status === 'pending_approval' ||
                selectedTicket.status === 'rejected' ? (
                  <div className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                    <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                    <span>
                      This ticket is <strong>{selectedTicket.status.replace('_', ' ')}</strong> and
                      cannot be modified directly. Review it in{' '}
                      <Link to="/approvals" className="underline">
                        Pending Approvals
                      </Link>
                      .
                    </span>
                  </div>
                ) : (
                  <div className="space-y-2">
                    <p className="text-xs font-semibold text-slate-300">Update Status</p>
                    <div className="flex flex-wrap gap-2">
                      {['open', 'in_progress', 'resolved', 'closed'].map((st) => (
                        <button
                          key={st}
                          type="button"
                          onClick={() => handleStatusUpdate(selectedTicket.id, st)}
                          disabled={selectedTicket.status === st}
                          className="rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs capitalize text-slate-200 hover:bg-slate-700 disabled:opacity-40"
                        >
                          {st.replace('_', ' ')}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Ticket Audit Trail
                  </h4>
                  <ul className="mt-2 space-y-2 text-xs">
                    {(selectedTicket.audit_trail || []).map((entry, idx) => (
                      <li
                        key={`${entry.event}-${idx}`}
                        className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5"
                      >
                        <p className="font-semibold text-indigo-300">
                          {entry.event} · {entry.actor_name}
                        </p>
                        <p className="mt-0.5 text-slate-400">{entry.details}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <p className="py-10 text-center text-xs text-slate-400">
                Select a ticket to inspect its details and immutable audit trail.
              </p>
            )}
          </aside>
        </div>
      )}
    </div>
  )
}
