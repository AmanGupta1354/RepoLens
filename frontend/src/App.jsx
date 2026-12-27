import { useEffect, useState } from 'react'
import { startAnalysis } from './api.js'
import Home from './components/Home.jsx'
import Logo from './components/Logo.jsx'
import Results from './components/Results.jsx'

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
      <header className="border-b border-line">
        <div className={`flex items-center justify-between px-6 py-1.5 ${analysisId ? '' : 'mx-auto max-w-7xl'}`}>
          <button type="button" onClick={() => open(null)} className="min-h-11 text-lg font-semibold text-primary">
            <Logo />
          </button>
          {analysisId && (
            <button type="button" onClick={() => open(null)} className="min-h-11 text-sm font-semibold text-primary hover:underline">
              New analysis
            </button>
          )}
        </div>
      </header>
      <main className={`relative flex min-h-0 flex-1 flex-col ${analysisId ? 'overflow-y-auto' : ''}`}>
        {analysisId ? (
          <Results key={analysisId} analysisId={analysisId} onRestart={() => open(null)} onRetry={analyse} />
        ) : (
          <Home onSubmit={analyse} busy={busy} error={error} />
        )}
      </main>
    </div>
  )
}
