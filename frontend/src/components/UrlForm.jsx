import { ArrowRight, LoaderCircle } from 'lucide-react'
import { useState } from 'react'

export default function UrlForm({ onSubmit, busy, error }) {
  const [url, setUrl] = useState('')

  function submit(event) {
    event.preventDefault()
    if (url.trim() && !busy) onSubmit(url.trim())
  }

  return (
    <form onSubmit={submit} noValidate>
      <label htmlFor="repo-url" className="text-sm font-semibold">
        GitHub repository address
      </label>
      <div className="mt-2 flex flex-col gap-2 sm:flex-row">
        <input
          id="repo-url"
          type="url"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          placeholder="https://github.com/owner/repo"
          autoComplete="off"
          spellCheck="false"
          aria-invalid={Boolean(error)}
          aria-describedby={error ? 'url-error' : 'url-note'}
          className="min-h-11 min-w-0 flex-1 rounded border border-secondary bg-white px-3 font-mono text-sm placeholder:text-secondary-dark"
        />
        <button
          type="submit"
          disabled={busy || !url.trim()}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded bg-primary px-5 font-semibold text-white transition-colors hover:bg-primary-dark disabled:cursor-not-allowed disabled:opacity-60"
        >
          {busy ? 'Starting' : 'Analyse'}
          {busy ? (
            <LoaderCircle aria-hidden="true" size={18} className="motion-safe:animate-spin" />
          ) : (
            <ArrowRight aria-hidden="true" size={18} />
          )}
        </button>
      </div>
      {error && (
        <p id="url-error" role="alert" className="mt-2 text-danger">
          {error}
        </p>
      )}
      <p id="url-note" className="mt-2 text-sm text-secondary-dark">
        Public repositories only: free LLM providers may use submitted code.
      </p>
    </form>
  )
}
