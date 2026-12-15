import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Search, Trash2, UserPlus, X } from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { CustomerStatusBadge, RiskBadge } from '../components/StatusBadges'
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
} from '../components/StateFeedback'

const INITIAL_FORM = {
  name: '',
  email: '',
  company: '',
  plan_tier: 'pro',
  status: 'active',
  mrr: '299',
  tags: '',
}

export function CustomersPage() {
  const [customers, setCustomers] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [planFilter, setPlanFilter] = useState('')

  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState(INITIAL_FORM)
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState('')

  const fetchCustomers = useCallback(
    async (signal) => {
      setLoading(true)
      setError(null)
      try {
        const res = await retainiqApi.listCustomers(
          {
            search: search.trim() || undefined,
            status: statusFilter || undefined,
            plan_tier: planFilter || undefined,
            limit: 50,
          },
          signal,
        )
        setCustomers(res.items || [])
        setTotal(res.total ?? 0)
      } catch (err) {
        if (err.name !== 'AbortError') setError(err)
      } finally {
        setLoading(false)
      }
    },
    [search, statusFilter, planFilter],
  )

  useEffect(() => {
    const controller = new AbortController()
    const timer = setTimeout(() => {
      fetchCustomers(controller.signal)
    }, 200)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [fetchCustomers])

  const handleCreateCustomer = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    setFormError('')
    try {
      await retainiqApi.createCustomer({
        name: form.name.trim(),
        email: form.email.trim(),
        company: form.company.trim() || null,
        plan_tier: form.plan_tier,
        status: form.status,
        mrr: Number(form.mrr) || 0,
        tags: form.tags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
      })
      setForm(INITIAL_FORM)
      setShowCreate(false)
      fetchCustomers()
    } catch (err) {
      setFormError(err.message || 'Failed to create customer.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleDelete = async (customerId, name) => {
    if (!window.confirm(`Delete customer "${name}"?`)) return
    try {
      await retainiqApi.deleteCustomer(customerId)
      fetchCustomers()
    } catch (err) {
      setError(err)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Customers"
        description={`Browse customer accounts, search by name/company, and monitor churn risk (${total} matching).`}
        actions={
          <button
            type="button"
            onClick={() => setShowCreate((prev) => !prev)}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500"
          >
            {showCreate ? <X className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
            {showCreate ? 'Close Form' : 'New Customer'}
          </button>
        }
      />

      {showCreate ? (
        <form
          onSubmit={handleCreateCustomer}
          className="rounded-2xl border border-indigo-500/30 bg-slate-900/80 p-5 space-y-4"
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <UserPlus className="h-4 w-4 text-indigo-400" />
            Create Customer Profile
          </div>

          {formError ? (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {formError}
            </div>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="block text-xs text-slate-300">Name *</label>
              <input
                type="text"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Elena Rostova"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-300">Email *</label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="elena@cloudpulse.dev"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-300">Company</label>
              <input
                type="text"
                value={form.company}
                onChange={(e) => setForm({ ...form, company: e.target.value })}
                placeholder="CloudPulse"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-300">Plan Tier</label>
              <select
                value={form.plan_tier}
                onChange={(e) => setForm({ ...form, plan_tier: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                <option value="free">Free</option>
                <option value="starter">Starter</option>
                <option value="pro">Pro</option>
                <option value="enterprise">Enterprise</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-300">Account Status</label>
              <select
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                <option value="active">Active</option>
                <option value="at_risk">At Risk</option>
                <option value="churned">Churned</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-300">MRR ($)</label>
              <input
                type="number"
                min="0"
                step="0.01"
                value={form.mrr}
                onChange={(e) => setForm({ ...form, mrr: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs text-slate-300">Tags (comma-separated)</label>
            <input
              type="text"
              value={form.tags}
              onChange={(e) => setForm({ ...form, tags: e.target.value })}
              placeholder="enterprise, q4-renewal"
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="rounded-lg border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {submitting ? 'Creating...' : 'Create Customer'}
            </button>
          </div>
        </form>
      ) : null}

      {/* Search & Filters */}
      <div className="grid gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, email, or company..."
            className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
        >
          <option value="">All Account Statuses</option>
          <option value="active">Active</option>
          <option value="at_risk">At Risk</option>
          <option value="churned">Churned</option>
        </select>

        <select
          value={planFilter}
          onChange={(e) => setPlanFilter(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
        >
          <option value="">All Plan Tiers</option>
          <option value="free">Free</option>
          <option value="starter">Starter</option>
          <option value="pro">Pro</option>
          <option value="enterprise">Enterprise</option>
        </select>
      </div>

      <ErrorBanner error={error} onRetry={() => fetchCustomers()} />

      {loading ? (
        <LoadingState message="Fetching customers..." />
      ) : customers.length === 0 ? (
        <EmptyState
          title="No customers found"
          description="Try clearing your search filters or create a new customer profile."
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-5 py-3.5">Customer</th>
                  <th className="px-4 py-3.5">Plan & MRR</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-4 py-3.5">Heuristic Risk</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {customers.map((customer) => (
                  <tr key={customer.id} className="hover:bg-slate-800/30">
                    <td className="px-5 py-3.5">
                      <Link
                        to={`/customers/${customer.id}`}
                        className="font-semibold text-white hover:text-indigo-300"
                      >
                        {customer.name}
                      </Link>
                      <p className="text-xs text-slate-400">
                        {customer.company ? `${customer.company} · ` : ''}
                        {customer.email}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="capitalize text-slate-200">{customer.plan_tier}</span>
                      <p className="text-xs text-slate-400">
                        ${Number(customer.mrr || 0).toLocaleString()}/mo
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <CustomerStatusBadge status={customer.status} />
                    </td>
                    <td className="px-4 py-3.5">
                      {customer.churn_risk ? (
                        <RiskBadge
                          level={customer.churn_risk.risk_level}
                          score={customer.churn_risk.score}
                        />
                      ) : (
                        <span className="text-xs text-slate-500">Unassessed</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <Link
                          to={`/customers/${customer.id}`}
                          className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                        >
                          Details
                        </Link>
                        <button
                          type="button"
                          onClick={() => handleDelete(customer.id, customer.name)}
                          className="rounded-lg border border-rose-500/20 bg-rose-500/10 p-1.5 text-rose-300 hover:bg-rose-500/20"
                          title="Delete customer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
