import { CircleCheck, CircleMinus } from 'lucide-react'
import { useEffect, useState } from 'react'

// Phase 0 page: shows that the frontend reaches the backend and which providers are ready.
export default function App() {
  const [health, setHealth] = useState(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    fetch('/api/health')
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json()
      })
      .then(setHealth)
      .catch(() => setFailed(true))
  }, [])

  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <h1 className="text-3xl font-semibold text-primary">RepoLens</h1>
      <p className="mt-3">Setup check. Repository analysis is not built yet.</p>

      <h2 className="mt-10 text-lg font-semibold">Model providers</h2>
      {failed && (
        <p role="alert" className="mt-3">
          The backend did not respond. Start both servers with <code className="font-mono">python scripts/dev.py</code>.
        </p>
      )}
      {!failed && !health && <p className="mt-3">Checking the backend...</p>}
      {health && (
        <ul className="mt-3 divide-y divide-line border-y border-line">
          {health.providers.map(({ name, usable, reason }) => (
            <li key={name} className="flex items-center gap-3 py-3">
              {usable ? (
                <CircleCheck aria-hidden="true" size={18} className="shrink-0 text-primary" />
              ) : (
                <CircleMinus aria-hidden="true" size={18} className="shrink-0 text-secondary" />
              )}
              <span className="w-16 shrink-0 font-mono text-sm">{name}</span>
              <span>{usable ? 'Key found, not tested' : `Not available: ${reason}`}</span>
            </li>
          ))}
        </ul>
      )}

      <p className="mt-10 text-sm">
        Public repositories only: free LLM providers may use submitted code.
      </p>
    </main>
  )
}
