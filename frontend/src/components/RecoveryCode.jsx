// The code is shown once, because the server keeps only its hash.
import { Check, Copy } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import SiteHeader from './SiteHeader.jsx'

export default function RecoveryCode({ code, onDone }) {
  const [copied, setCopied] = useState(null)
  const title = useRef(null)
  useEffect(() => title.current.focus(), []) // the form is gone, so the keyboard goes on here

  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied('Copied.')
    } catch {
      setCopied('Your browser did not allow copying. Write the code down.')
    }
  }

  return (
    <>
      <SiteHeader />
      <main id="main" className="account-page">
        <h1 ref={title} tabIndex={-1}>
          Save your recovery code.
        </h1>
        <p className="muted">
          It is the only way to set a new password if you forget yours. RepoLens cannot send it to you, and it is not shown again.
        </p>
        <p className="recovery-code">
          <code>{code}</code>
        </p>
        <div className="recovery-actions">
          <button type="button" className="button" onClick={copy}>
            {copied === 'Copied.' ? <Check aria-hidden="true" size={18} /> : <Copy aria-hidden="true" size={18} />} Copy the code
          </button>
          <button type="button" className="button primary" onClick={onDone}>
            I saved it
          </button>
        </div>
        <p role="status" className="muted small">
          {copied}
        </p>
      </main>
    </>
  )
}
