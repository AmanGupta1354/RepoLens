import { ArrowRight, LoaderCircle } from 'lucide-react'
import { useState } from 'react'

// The same rule as in the backend, which checks the address again.
const REPOSITORY = /^https:\/\/github\.com\/[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9._-]{1,100}\/?$/
const HINT = 'Enter a public repository address like https://github.com/owner/repo'

export default function UrlForm({ onSubmit, busy, error, note, first = '' }) {
  const [url, setUrl] = useState(first)
  const [invalid, setInvalid] = useState(false)
  const problem = invalid ? HINT : error

  function submit(event) {
    event.preventDefault()
    if (busy) return
    const address = url.trim()
    setInvalid(!REPOSITORY.test(address))
    if (REPOSITORY.test(address)) onSubmit(address)
  }

  return (
    <form className="url-form" onSubmit={submit} noValidate>
      <label htmlFor="repo-url">GitHub repository address</label>
      <div className="url-row">
        <input
          id="repo-url"
          type="url"
          value={url}
          onChange={(event) => {
            setUrl(event.target.value)
            setInvalid(false)
          }}
          placeholder="https://github.com/owner/repo"
          autoComplete="off"
          spellCheck={false}
          aria-invalid={Boolean(problem)}
          aria-describedby={problem ? 'url-error url-notes' : 'url-notes'}
        />
        <button type="submit" className="button primary" disabled={busy}>
          {busy ? 'Starting' : 'Analyze repository'}
          {busy ? <LoaderCircle aria-hidden="true" size={18} className="turning" /> : <ArrowRight aria-hidden="true" size={18} />}
        </button>
      </div>
      {problem && (
        <p id="url-error" role="alert" className="problem">
          {problem}
        </p>
      )}
      <div id="url-notes" className="url-notes">
        <p>A full analysis takes 5 to 10 minutes.{note && ` ${note}`}</p>
        <p>Public repositories only: free LLM providers may use submitted code.</p>
      </div>
    </form>
  )
}
