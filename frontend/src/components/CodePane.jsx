import { X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { getFile } from '../api.js'

// Shows the file at target.path, with lines target.start to target.end highlighted.
export default function CodePane({ analysisId, target, onClose }) {
  const { path } = target
  const [file, setFile] = useState(null)
  const [error, setError] = useState(null)
  const [range, setRange] = useState(null)
  const firstLine = useRef(null)
  const closeButton = useRef(null)

  // On a small screen this covers the page, so the keyboard and screen readers have to move here too.
  useEffect(() => {
    if (window.matchMedia?.('(max-width: 1023px)').matches) closeButton.current.focus()
  }, [])

  useEffect(() => {
    let current = true // ignore a slow answer for a file the user has already left
    setFile(null)
    setError(null)
    getFile(analysisId, path)
      .then((result) => current && setFile(result))
      .catch((problem) => current && setError(problem.message))
    return () => {
      current = false
    }
  }, [analysisId, path])

  // Runs for every click, even on the same citation, because each click makes a new target.
  useEffect(() => setRange(target.start ? { start: target.start, end: target.end } : null), [target])

  useEffect(() => {
    firstLine.current?.scrollIntoView?.({ block: 'center' })
  }, [range, file])

  useEffect(() => {
    const onKeyDown = (event) => event.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  function jump(event) {
    const symbol = event.target.value && file.symbols[Number(event.target.value)] // "Go to..." has no value, and Number('') is 0
    setRange(symbol ? { start: symbol.start_line, end: symbol.end_line } : null)
  }

  const lines = file?.text?.replace(/\n$/, '').split('\n')
  return (
    <section aria-label={`Contents of ${path}`} className="fixed inset-0 z-10 flex min-h-0 min-w-0 flex-col bg-paper lg:static">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line py-2 pr-4 pl-2">
        <button ref={closeButton} type="button" onClick={onClose} aria-label="Close this file" className="inline-flex size-11 shrink-0 items-center justify-center text-primary hover:bg-line/60 lg:size-9">
          <X aria-hidden="true" size={18} />
        </button>
        <h2 className="min-w-0 flex-1 basis-56 font-mono text-sm font-normal break-all">{path}</h2>
        {file?.symbols.length > 0 && (
          <select
            aria-label="Go to a function or class"
            defaultValue=""
            onChange={jump}
            key={path}
            className="min-h-9 max-w-full sm:max-w-52 rounded border border-secondary bg-white px-2 text-sm"
          >
            <option value="">Go to...</option>
            {file.symbols.map((symbol, index) => (
              <option key={index} value={index}>
                {`${symbol.qualname} (${symbol.start_line}-${symbol.end_line})`}
              </option>
            ))}
          </select>
        )}
        {file?.note && <p className="w-full pl-2 text-sm">{file.note}</p>}
        {file?.reasons.length > 0 && <p className="w-full pl-2 text-sm text-secondary-dark">Ranked as: {file.reasons.join('; ')}</p>}
        {file?.problem && <p className="w-full pl-2 text-sm text-danger">This file {file.problem}, so some functions may be missing.</p>}
      </header>

      {error && <p role="alert" className="p-4 text-danger">{error}</p>}
      {!error && !file && <p className="p-4 text-secondary-dark">Loading file...</p>}
      {file && file.skip_reason && <p className="p-4">Skipped: {file.skip_reason}. Its contents were not read.</p>}
      {file && !file.skip_reason && file.text === '' && <p className="p-4">This file is empty.</p>}
      {file && file.text && (
        <div className="min-h-0 flex-1 overflow-auto bg-white">
          <table className="w-full border-collapse font-mono text-[13px] leading-5">
            <tbody>
              {lines.map((line, index) => {
                const number = index + 1
                const marked = range && number >= range.start && number <= range.end
                return (
                  <tr key={number} ref={number === range?.start ? firstLine : null} className={marked ? 'bg-accent/35' : ''}>
                    <td className="w-px pr-4 pl-4 text-right align-top text-secondary-dark select-none">{number}</td>
                    <td className="pr-4 whitespace-pre">{line}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
