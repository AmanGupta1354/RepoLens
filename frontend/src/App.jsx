import { useEffect, useState } from 'react'
import { startAnalysis } from './api.js'
import Results from './components/Results.jsx'
import UrlForm from './components/UrlForm.jsx'

// The open analysis lives in the address bar, so reload and the back button work.
const idFromAddress = () => new URLSearchParams(window.location.search).get('analysis')

export default function App() {
  const [analysisId, setAnalysisId] = useState(idFromAddress)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    const update = () => setAnalysisId(idFromAddress())
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])

  function open(id) {
    window.history.pushState(null, '', id ? `?analysis=${id}` : window.location.pathname)
    setAnalysisId(id)
  }

  async function analyse(url) {
    setBusy(true)
    setError(null)
    try {
      open((await startAnalysis(url)).id)
    } catch (problem) {
      if (analysisId) open(null) // the form is where errors are shown
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={`flex flex-col ${analysisId ? 'h-dvh' : 'min-h-dvh'}`}>
      <header className="flex items-center justify-between border-b border-line px-6 py-3">
        <button type="button" onClick={() => open(null)} className="min-h-11 text-lg font-semibold text-primary">
          RepoLens
        </button>
        {analysisId && (
          <button type="button" onClick={() => open(null)} className="min-h-11 text-sm font-semibold text-primary hover:underline">
            New analysis
          </button>
        )}
      </header>
      <main className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        {analysisId ? (
          <Results key={analysisId} analysisId={analysisId} onRestart={() => open(null)} onRetry={analyse} />
        ) : (
          <div className="w-full max-w-3xl px-6 py-14 sm:py-24">
            <h1 className="text-3xl font-semibold text-balance sm:text-4xl">Find your way around an unfamiliar codebase</h1>
            <p className="mt-4 mb-10 max-w-prose text-lg">
              RepoLens downloads a public repository, reads its code without running it, and explains it.
              Every statement links to the lines it is based on.
            </p>
            <UrlForm onSubmit={analyse} busy={busy} error={error} />
          </div>
        )}
      </main>
    </div>
  )
}
