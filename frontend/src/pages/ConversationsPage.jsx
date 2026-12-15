import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, X } from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { useAsyncData } from '../hooks/useAsyncData'
import { ConversationTimeline } from '../components/ConversationTimeline'
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
} from '../components/StateFeedback'

export function ConversationsPage() {
  const [customerFilter, setCustomerFilter] = useState('')
  const [channelFilter, setChannelFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')

  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({
    customer_id: '',
    channel: 'support_ticket',
    subject: '',
    sender: 'customer',
    content: '',
  })
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState('')

  const fetchData = useCallback(
    async (signal) => {
      const [convRes, custRes] = await Promise.all([
        retainiqApi.listConversations(
          {
            customer_id: customerFilter || undefined,
            channel: channelFilter || undefined,
            status: statusFilter || undefined,
            limit: 50,
          },
          signal,
        ),
        retainiqApi.listCustomers({ limit: 100 }, signal),
      ])
      return {
        conversations: convRes.items || [],
        customers: custRes.items || [],
      }
    },
    [customerFilter, channelFilter, statusFilter],
  )

  const { data, loading, error, reload: loadConversations } = useAsyncData(fetchData)
  const conversations = data?.conversations || []
  const customers = data?.customers || []
  const effectiveCustomerId = form.customer_id || customers[0]?.id || ''

  const customerMap = Object.fromEntries(customers.map((c) => [c.id, c]))

  const handleSubmit = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    setFormError('')
    try {
      await retainiqApi.createConversation({
        customer_id: effectiveCustomerId,
        channel: form.channel,
        subject: form.subject.trim(),
        messages: [{ sender: form.sender, content: form.content.trim() }],
      })
      setShowForm(false)
      setForm((prev) => ({ ...prev, subject: '', content: '' }))
      loadConversations()
    } catch (err) {
      setFormError(err.message || 'Failed to record conversation.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Conversation History"
        description="Chronological customer interactions across support tickets, chat, email, and call transcripts."
        actions={
          <button
            type="button"
            onClick={() => setShowForm((prev) => !prev)}
            disabled={customers.length === 0}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {showForm ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
            {showForm ? 'Close' : 'Record Conversation'}
          </button>
        }
      />

      {showForm ? (
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-indigo-500/30 bg-slate-900/80 p-5 space-y-4"
        >
          <h2 className="text-sm font-semibold text-white">New Customer Conversation</h2>
          {formError ? (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {formError}
            </div>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="block text-xs text-slate-300">Customer *</label>
              <select
                required
                value={effectiveCustomerId}
                onChange={(e) => setForm({ ...form, customer_id: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              >
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.email})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-300">Channel</label>
              <select
                value={form.channel}
                onChange={(e) => setForm({ ...form, channel: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              >
                <option value="support_ticket">Support Ticket</option>
                <option value="chat">Live Chat</option>
                <option value="email">Email</option>
                <option value="call_transcript">Call Transcript</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-300">Sender</label>
              <select
                value={form.sender}
                onChange={(e) => setForm({ ...form, sender: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              >
                <option value="customer">Customer</option>
                <option value="agent">Agent</option>
              </select>
            </div>
          </div>

          <input
            type="text"
            required
            placeholder="Subject line..."
            value={form.subject}
            onChange={(e) => setForm({ ...form, subject: e.target.value })}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />

          <textarea
            rows={3}
            required
            placeholder="Message content..."
            value={form.content}
            onChange={(e) => setForm({ ...form, content: e.target.value })}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-lg border border-slate-700 px-3.5 py-2 text-xs text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {submitting ? 'Saving & Analyzing...' : 'Save Conversation'}
            </button>
          </div>
        </form>
      ) : null}

      <div className="grid gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3">
        <select
          value={customerFilter}
          onChange={(e) => setCustomerFilter(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="">All Customers</option>
          {customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>

        <select
          value={channelFilter}
          onChange={(e) => setChannelFilter(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="">All Channels</option>
          <option value="support_ticket">Support Ticket</option>
          <option value="chat">Chat</option>
          <option value="email">Email</option>
          <option value="call_transcript">Call Transcript</option>
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="pending">Pending</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      <ErrorBanner error={error} onRetry={() => loadConversations()} />

      {loading ? (
        <LoadingState message="Loading conversation timeline..." />
      ) : conversations.length === 0 ? (
        <EmptyState
          title="No conversations recorded"
          description="Select a customer and record a conversation to populate the timeline and churn signals."
        />
      ) : (
        <div className="space-y-4">
          {conversations.map((conv) => {
            const owner = customerMap[conv.customer_id]
            return (
              <div key={conv.id} className="space-y-1.5">
                {owner ? (
                  <div className="flex items-center justify-between px-1 text-xs text-slate-400">
                    <span>
                      Customer:{' '}
                      <Link
                        to={`/customers/${owner.id}`}
                        className="font-semibold text-indigo-300 hover:underline"
                      >
                        {owner.name}
                      </Link>
                      {owner.company ? ` (${owner.company})` : ''}
                    </span>
                  </div>
                ) : null}
                <ConversationTimeline conversations={[conv]} />
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
