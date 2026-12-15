import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import {
  BookOpen,
  Bot,
  CheckSquare,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  MessageSquareText,
  ShieldCheck,
  Ticket,
  Users,
  X,
} from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { useAuth } from '../hooks/useAuth'
import { EmployeeAuthModal } from './EmployeeAuthModal'

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/customers', label: 'Customers', icon: Users },
  { to: '/conversations', label: 'Conversations', icon: MessageSquareText },
  { to: '/ai-analysis', label: 'AI Analysis', icon: Bot },
  { to: '/knowledge', label: 'Knowledge Base', icon: BookOpen },
  { to: '/tickets', label: 'Support Tickets', icon: Ticket },
  { to: '/approvals', label: 'Pending Approvals', icon: CheckSquare },
]

export function Layout({ children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [healthState, setHealthState] = useState({ status: 'checking', database: 'unknown' })
  const { employee, isAuthenticated, openAuthModal, logout } = useAuth()

  useEffect(() => {
    const controller = new AbortController()
    retainiqApi
      .getHealth(controller.signal)
      .then((res) => setHealthState({ status: res.status || 'ok', database: res.database || 'unknown' }))
      .catch((err) => {
        if (err.name !== 'AbortError') {
          setHealthState({ status: 'offline', database: 'disconnected' })
        }
      })
    return () => controller.abort()
  }, [])

  const navContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/20 text-sm font-bold text-indigo-300 ring-1 ring-indigo-500/40">
              RQ
            </div>
            <div>
              <p className="text-base font-bold tracking-tight text-white">RetainIQ</p>
              <p className="text-[11px] text-slate-400">Retention Intelligence</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="space-y-1 px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'bg-indigo-500/15 text-indigo-300 ring-1 ring-indigo-500/30'
                    : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-100'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      <div className="space-y-3 border-t border-slate-800/80 p-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2.5 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">API Status</span>
            <span className="inline-flex items-center gap-1.5 font-medium text-slate-200">
              <span
                className={`h-2 w-2 rounded-full ${
                  healthState.status === 'ok'
                    ? 'bg-emerald-400'
                    : healthState.status === 'checking'
                      ? 'bg-amber-400 animate-pulse'
                      : 'bg-rose-400'
                }`}
              />
              {healthState.status === 'ok' ? 'Online' : healthState.status === 'checking' ? 'Checking' : 'Offline'}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
            <span>MongoDB</span>
            <span className="capitalize">{healthState.database}</span>
          </div>
        </div>

        {isAuthenticated ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3 text-xs">
            <div className="flex items-center gap-2 text-emerald-300">
              <ShieldCheck className="h-4 w-4 shrink-0" />
              <span className="truncate font-semibold">{employee.name}</span>
            </div>
            <p className="mt-0.5 truncate text-[11px] text-slate-400">{employee.role}</p>
            <button
              type="button"
              onClick={logout}
              className="mt-2.5 inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={openAuthModal}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-indigo-500/30 bg-indigo-500/15 px-3 py-2 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-500/25"
          >
            <LogIn className="h-3.5 w-3.5" />
            Employee Sign In
          </button>
        )}
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 lg:flex">
      {/* Mobile drawer backdrop */}
      {sidebarOpen ? (
        <div
          className="fixed inset-0 z-30 bg-slate-950/70 backdrop-blur-xs lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 border-r border-slate-800/80 bg-slate-900/95 transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {navContent}
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-800/80 bg-slate-950/90 px-4 py-3 backdrop-blur lg:hidden">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border border-slate-800 bg-slate-900 p-2 text-slate-200"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="text-sm font-bold text-white">RetainIQ</span>
          </div>
          <span className="text-xs text-slate-400">
            {isAuthenticated ? employee.name : 'Guest View'}
          </span>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>

      <EmployeeAuthModal />
    </div>
  )
}
