import { useCallback, useState } from 'react'
import {
  BookOpen,
  CheckCircle2,
  FileText,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { retainiqApi } from '../api/retainiq'
import { useAsyncData } from '../hooks/useAsyncData'
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
} from '../components/StateFeedback'

export function KnowledgeBasePage() {
  const [selectedFile, setSelectedFile] = useState(null)
  const [dragActive, setDragActive] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadSuccess, setUploadSuccess] = useState('')
  const [uploadError, setUploadError] = useState(null)

  const [question, setQuestion] = useState('')
  const [queryMode, setQueryMode] = useState('rag') // 'rag' | 'search'
  const [querying, setQuerying] = useState(false)
  const [queryError, setQueryError] = useState(null)
  const [ragAnswer, setRagAnswer] = useState(null)
  const [searchResults, setSearchResults] = useState(null)

  const fetchDocsList = useCallback(async (signal) => {
    const res = await retainiqApi.listDocuments(signal)
    return res.items || []
  }, [])

  const {
    data: docItems,
    loading: loadingDocs,
    error: docsError,
    setError: setDocsError,
    reload: fetchDocuments,
  } = useAsyncData(fetchDocsList)
  const documents = docItems || []

  const handleUpload = async (fileToUpload) => {
    const target = fileToUpload || selectedFile
    if (!target) return
    setUploading(true)
    setUploadError(null)
    setUploadSuccess('')
    try {
      const res = await retainiqApi.uploadDocument(target)
      setUploadSuccess(
        `Indexed "${res.document_name}" (${res.chunk_count} chunks via ${res.embedding_model}).`,
      )
      setSelectedFile(null)
      fetchDocuments()
    } catch (err) {
      setUploadError(err)
    } finally {
      setUploading(false)
    }
  }

  const handleDeleteDoc = async (docId, name) => {
    if (!window.confirm(`Remove "${name}" from ChromaDB?`)) return
    try {
      await retainiqApi.deleteDocument(docId)
      fetchDocuments()
    } catch (err) {
      setDocsError(err)
    }
  }

  const handleQuerySubmit = async (e) => {
    e.preventDefault()
    if (!question.trim()) return
    setQuerying(true)
    setQueryError(null)
    setRagAnswer(null)
    setSearchResults(null)
    try {
      if (queryMode === 'rag') {
        const res = await retainiqApi.queryKnowledge({ question: question.trim(), top_k: 4 })
        setRagAnswer(res)
      } else {
        const res = await retainiqApi.searchKnowledge({ query: question.trim(), top_k: 4 })
        setSearchResults(res)
      }
    } catch (err) {
      setQueryError(err)
    } finally {
      setQuerying(false)
    }
  }

  const sourcesList = ragAnswer?.sources || searchResults?.results || []
  const docNamesList = ragAnswer?.document_names || searchResults?.document_names || []

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge Base (RAG)"
        description="Upload PDF or TXT company policies into ChromaDB and query grounded responses with source references."
      />

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Upload Panel */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <UploadCloud className="h-4 w-4 text-indigo-400" />
            Upload Policy or Playbook Document
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragActive(true)
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragActive(false)
              const dropped = e.dataTransfer.files?.[0]
              if (dropped) {
                setSelectedFile(dropped)
                handleUpload(dropped)
              }
            }}
            className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-6 text-center transition ${
              dragActive
                ? 'border-indigo-400 bg-indigo-500/10'
                : 'border-slate-700 bg-slate-950/50'
            }`}
          >
            <UploadCloud className="h-8 w-8 text-indigo-400" />
            <p className="mt-2 text-sm font-medium text-slate-200">
              Drag & drop a <code className="text-indigo-300">.pdf</code> or{' '}
              <code className="text-indigo-300">.txt</code> file here
            </p>
            <p className="mt-1 text-xs text-slate-400">Max 10 MB · Duplicate files rejected cleanly</p>
            <label className="mt-4 cursor-pointer rounded-xl border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-100 hover:bg-slate-700">
              Choose File
              <input
                type="file"
                accept=".pdf,.txt"
                className="hidden"
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              />
            </label>
            {selectedFile ? (
              <p className="mt-2 text-xs text-indigo-300">
                Selected: {selectedFile.name} ({Math.ceil(selectedFile.size / 1024)} KB)
              </p>
            ) : null}
          </div>

          {uploadSuccess ? (
            <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>{uploadSuccess}</span>
            </div>
          ) : null}

          <ErrorBanner error={uploadError} />

          <button
            type="button"
            onClick={() => handleUpload()}
            disabled={!selectedFile || uploading}
            className="w-full rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {uploading ? 'Extracting, Chunking & Embedding...' : 'Upload & Index Document'}
          </button>
        </section>

        {/* Indexed Documents */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <BookOpen className="h-4 w-4 text-indigo-400" />
              Indexed Documents ({documents.length})
            </div>
          </div>

          <ErrorBanner error={docsError} onRetry={() => fetchDocuments()} />

          {loadingDocs ? (
            <LoadingState message="Loading ChromaDB documents..." />
          ) : documents.length === 0 ? (
            <EmptyState
              title="Knowledge base is empty"
              description="Upload a PDF or TXT playbook to enable grounded RAG answers."
            />
          ) : (
            <div className="space-y-2.5">
              {documents.map((doc) => (
                <div
                  key={doc.document_id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3.5"
                >
                  <div className="min-w-0 flex items-center gap-3">
                    <FileText className="h-4 w-4 shrink-0 text-indigo-400" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-white">{doc.document_name}</p>
                      <p className="text-xs text-slate-400 uppercase">
                        {doc.file_type} · {doc.chunk_count} chunk(s)
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDeleteDoc(doc.document_id, doc.document_name)}
                    className="rounded-lg border border-rose-500/20 bg-rose-500/10 p-1.5 text-rose-300 hover:bg-rose-500/20"
                    title="Delete document"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* RAG Query & Semantic Search */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Sparkles className="h-4 w-4 text-indigo-400" />
            Ask Knowledge Base / Semantic Search
          </div>
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950 p-1 text-xs">
            <button
              type="button"
              onClick={() => setQueryMode('rag')}
              className={`rounded-lg px-3 py-1 font-medium ${
                queryMode === 'rag' ? 'bg-indigo-600 text-white' : 'text-slate-400'
              }`}
            >
              Grounded RAG Answer
            </button>
            <button
              type="button"
              onClick={() => setQueryMode('search')}
              className={`rounded-lg px-3 py-1 font-medium ${
                queryMode === 'search' ? 'bg-indigo-600 text-white' : 'text-slate-400'
              }`}
            >
              Semantic Search Only
            </button>
          </div>
        </div>

        <form onSubmit={handleQuerySubmit} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-500" />
            <input
              type="text"
              required
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a policy or retention question (e.g., What is our refund SLA?)"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pl-9 pr-3 text-sm text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={querying}
            className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {querying ? 'Searching...' : queryMode === 'rag' ? 'Ask Gemini RAG' : 'Search Chunks'}
          </button>
        </form>

        <ErrorBanner error={queryError} />

        {ragAnswer ? (
          <div className="rounded-2xl border border-indigo-500/30 bg-slate-950/70 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                  ragAnswer.grounded
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-amber-500/15 text-amber-300'
                }`}
              >
                {ragAnswer.grounded ? 'Grounded in Knowledge Base' : 'Insufficient Context'}
              </span>
              <span className="text-xs text-slate-400">
                {ragAnswer.model} · {ragAnswer.embedding_model}
              </span>
            </div>
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">
              {ragAnswer.answer}
            </p>
          </div>
        ) : null}

        {sourcesList.length > 0 ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
              <span>Referenced Documents:</span>
              {docNamesList.map((name) => (
                <span
                  key={name}
                  className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 font-medium text-slate-200"
                >
                  {name}
                </span>
              ))}
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              {sourcesList.map((src) => (
                <div
                  key={`${src.source_id}-${src.document_id}-${src.chunk_index}`}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2 font-semibold text-indigo-300">
                    <span>
                      [{src.source_id}] {src.document_name}
                    </span>
                    <span className="text-emerald-300">
                      {(src.similarity_score * 100).toFixed(1)}% match
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {src.page_number ? `Page ${src.page_number} · ` : ''}Chunk #{src.chunk_index}
                  </p>
                  <p className="mt-2 whitespace-pre-wrap leading-relaxed text-slate-300">
                    {src.excerpt}
                  </p>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </section>
    </div>
  )
}
