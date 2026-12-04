import { useCallback, useEffect, useState } from 'react'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const PLANNED_MODULES = [
  {
    title: 'Customer Signal Analysis',
    description:
      'Classify sentiment, detect intent, extract key issues, and compute explainable churn risk scores.',
    status: 'Upcoming',
  },
  {
    title: 'Grounded Knowledge (RAG)',
    description:
      'Upload company playbooks and policies for chunked semantic retrieval with source citations.',
    status: 'Upcoming',
  },
  {
    title: 'Human-Approved Actions',
    description:
      'Recommend retention responses and support tickets that require explicit human approval before execution.',
    status: 'Upcoming',
  },
]

function App() {
  const [health, setHealth] = useState(null)
  const [status, setStatus] = useState('loading') // 'loading' | 'online' | 'offline'
  const [errorMessage, setErrorMessage] = useState('')

  const fetchHealth = useCallback(async (signal) => {
    const response = await fetch(`${API_BASE_URL}/health`, { signal })
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }
    return response.json()
  }, [])

  const checkBackendHealth = useCallback(async () => {
    setStatus('loading')
    setErrorMessage('')

    try {
      const data = await fetchHealth()
      setHealth(data)
      setStatus('online')
    } catch (error) {
      setHealth(null)
      setStatus('offline')
      setErrorMessage(
        error instanceof Error ? error.message : 'Unable to reach backend API',
      )
    }
  }, [fetchHealth])

  useEffect(() => {
    const controller = new AbortController()

    fetchHealth(controller.signal)
      .then((data) => {
        setHealth(data)
        setStatus('online')
      })
      .catch((error) => {
        if (error instanceof DOMException && error.name === 'AbortError') {
          return
        }
        setHealth(null)
        setStatus('offline')
        setErrorMessage(
          error instanceof Error ? error.message : 'Unable to reach backend API',
        )
      })

    return () => controller.abort()
  }, [fetchHealth])

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800/80 bg-slate-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-500/20 text-sm font-bold text-indigo-300 ring-1 ring-indigo-500/40">
              RQ
            </div>
            <div>
              <span className="text-lg font-semibold tracking-tight text-white">
                RetainIQ
              </span>
              <span className="ml-2 rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-slate-300">
                v0.1.0
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs text-slate-400">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                status === 'online'
                  ? 'bg-emerald-400'
                  : status === 'loading'
                    ? 'bg-amber-400 animate-pulse'
                    : 'bg-rose-400'
              }`}
            />
            <span>
              API:{' '}
              {status === 'online'
                ? 'Connected'
                : status === 'loading'
                  ? 'Checking...'
                  : 'Offline'}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-16">
        <section className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
            Step 1 — Platform Foundation Initialized
          </div>
          <h1 className="mt-6 text-4xl font-bold tracking-tight text-white sm:text-5xl">
            Turn customer signals into{' '}
            <span className="text-indigo-400">retention actions.</span>
          </h1>
          <p className="mt-5 text-lg leading-relaxed text-slate-300">
            RetainIQ is a customer retention intelligence platform built with
            React, Tailwind CSS, FastAPI, MongoDB, ChromaDB, and Google Gemini.
          </p>
        </section>

        <section className="mt-12 rounded-2xl border border-slate-800 bg-slate-900/70 p-6 shadow-lg">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-white">
                Backend API Health Status
              </h2>
              <p className="mt-1 text-sm text-slate-400">
                Endpoint:{' '}
                <code className="rounded bg-slate-800 px-1.5 py-0.5 text-xs text-indigo-300">
                  {API_BASE_URL}/health
                </code>
              </p>
            </div>

            <button
              type="button"
              onClick={checkBackendHealth}
              disabled={status === 'loading'}
              className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-slate-100 transition hover:border-indigo-500/50 hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {status === 'loading' ? 'Checking...' : 'Check Health'}
            </button>
          </div>

          <div className="mt-5 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
            {status === 'online' && health ? (
              <dl className="grid gap-4 text-sm sm:grid-cols-4">
                <div>
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Status
                  </dt>
                  <dd className="mt-1 font-medium text-emerald-400">
                    {health.status}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Service
                  </dt>
                  <dd className="mt-1 font-medium text-slate-200">
                    {health.service}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Environment
                  </dt>
                  <dd className="mt-1 font-medium text-slate-200">
                    {health.environment}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wider text-slate-500">
                    Version
                  </dt>
                  <dd className="mt-1 font-medium text-slate-200">
                    {health.version}
                  </dd>
                </div>
              </dl>
            ) : status === 'loading' ? (
              <p className="text-sm text-amber-300">
                Connecting to FastAPI backend...
              </p>
            ) : (
              <p className="text-sm text-rose-300">
                Backend is unreachable ({errorMessage}). Start FastAPI with{' '}
                <code className="rounded bg-slate-800 px-1.5 py-0.5 text-xs text-slate-200">
                  uvicorn app.main:app --reload
                </code>
                .
              </p>
            )}
          </div>
        </section>

        <section className="mt-12 grid gap-6 md:grid-cols-3">
          {PLANNED_MODULES.map((module) => (
            <article
              key={module.title}
              className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-white">
                  {module.title}
                </h3>
                <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-slate-400">
                  {module.status}
                </span>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-slate-400">
                {module.description}
              </p>
            </article>
          ))}
        </section>
      </main>
    </div>
  )
}

export default App
