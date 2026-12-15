export function RiskBadge({ level, score }) {
  const styles = {
    low: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    medium: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    high: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  }
  const normalized = (level || 'low').toLowerCase()
  const label = normalized.charAt(0).toUpperCase() + normalized.slice(1)

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        styles[normalized] || styles.low
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          normalized === 'high'
            ? 'bg-rose-400'
            : normalized === 'medium'
              ? 'bg-amber-400'
              : 'bg-emerald-400'
        }`}
      />
      <span>
        {label}
        {typeof score === 'number' ? ` (${score}/100)` : ''}
      </span>
    </span>
  )
}

export function SentimentBadge({ sentiment }) {
  const styles = {
    positive: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    neutral: 'border-slate-600 bg-slate-800 text-slate-300',
    negative: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  }
  const normalized = (sentiment || 'neutral').toLowerCase()
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
        styles[normalized] || styles.neutral
      }`}
    >
      {normalized}
    </span>
  )
}

export function CustomerStatusBadge({ status }) {
  const styles = {
    active: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    at_risk: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    churned: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  }
  const label = (status || 'active').replace('_', ' ')
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
        styles[status] || styles.active
      }`}
    >
      {label}
    </span>
  )
}

export function PriorityBadge({ priority }) {
  const styles = {
    low: 'border-slate-700 bg-slate-800/80 text-slate-300',
    medium: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
    high: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    urgent: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  }
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
        styles[priority] || styles.medium
      }`}
    >
      {priority || 'medium'}
    </span>
  )
}

export function TicketStatusBadge({ status }) {
  const styles = {
    pending_approval: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    open: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300',
    in_progress: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
    resolved: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    closed: 'border-slate-700 bg-slate-800 text-slate-400',
    rejected: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  }
  const label = (status || 'pending_approval').replace('_', ' ')
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
        styles[status] || styles.pending_approval
      }`}
    >
      {label}
    </span>
  )
}

export function ApprovalStatusBadge({ status }) {
  const styles = {
    pending: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    approved: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    rejected: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  }
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
        styles[status] || styles.pending
      }`}
    >
      {status || 'pending'}
    </span>
  )
}
