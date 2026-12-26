import { ArrowLeft } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { getFile } from '../api.js'

// Shows one file. `range` ({ start, end }) highlights lines and scrolls to them.
export default function CodePane({ analysisId, path, onClose }) {
  const [file, setFile] = useState(null)
  const [error, setError] = useState(null)
  const [range, setRange] = useState(null)
  const firstLine = useRef(null)

  useEffect(() => {
    let current = true // ignore a slow answer for a file the user has already left
    setFile(null)
    setError(null)
    setRange(null)
    getFile(analysisId, path)
      .then((result) => current && setFile(result))
      .catch((problem) => current && setError(problem.message))
    return () => {
      current = false
    }
  }, [analysisId, path])

  useEffect(() => {
    firstLine.current?.scrollIntoView?.({ block: 'center' })
  }, [range])

  function jump(event) {
    const symbol = file.symbols[Number(event.target.value)]
    setRange(symbol ? { start: symbol.start_line, end: symbol.end_line } : null)
  }

  const lines = file?.text?.replace(/\n$/, '').split('\n')
  return (
    <section aria-label={`Contents of ${path}`} className="flex min-h-0 min-w-0 flex-col">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-4 py-2">
        <button type="button" onClick={onClose} className="inline-flex min-h-11 items-center gap-1 font-semibold text-primary lg:hidden">
          <ArrowLeft aria-hidden="true" size={18} /> Files
        </button>
        <h2 className="min-w-0 font-mono text-sm font-normal break-all">{path}</h2>
        {file?.symbols.length > 0 && (
          <select
            aria-label="Go to a function or class"
            defaultValue=""
            onChange={jump}
            key={path}
            className="ml-auto min-h-9 max-w-64 rounded border border-secondary bg-white px-2 text-sm"
          >
            <option value="">Go to...</option>
            {file.symbols.map((symbol, index) => (
              <option key={index} value={index}>
                {`${symbol.qualname} (${symbol.start_line}-${symbol.end_line})`}
              </option>
            ))}
          </select>
        )}
        {file?.reasons.length > 0 && <p className="w-full text-sm text-secondary-dark">Ranked as: {file.reasons.join('; ')}</p>}
        {file?.problem && <p className="w-full text-sm text-danger">This file {file.problem}, so some functions may be missing.</p>}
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
