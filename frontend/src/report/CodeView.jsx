// Shows one file over the middle column, with the cited lines marked and the findings of the file on top.
import { ArrowLeft } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { linesOf, placeOf, SEVERITY } from '../places.js'

// `target` is the place to show, `findings` are those of this file.
export default function CodeView({ target, findings, loadFile, onClose }) {
  const { path } = target
  const [file, setFile] = useState(null)
  const [error, setError] = useState(null)
  const [range, setRange] = useState(null)
  const firstLine = useRef(null)
  const back = useRef(null)

  useEffect(() => back.current.focus({ preventScroll: true }), []) // it covers the page, so the keyboard moves here too

  useEffect(() => {
    let current = true // ignore a slow answer for a file the reader has already left
    setFile(null)
    setError(null)
    loadFile(path).then(
      (result) => current && setFile(result),
      (problem) => current && setError(problem.message),
    )
    return () => {
      current = false
    }
  }, [loadFile, path])

  // Runs for every click, even on the same citation, because each click makes a new target.
  useEffect(() => setRange(target.start ? { start: target.start, end: target.end } : null), [target])

  useEffect(() => {
    firstLine.current?.scrollIntoView?.({ block: 'center' })
  }, [range, file])

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !document.querySelector('dialog[open]')) onClose() // a drawer closes first
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  function jump(event) {
    const symbol = event.target.value && file.symbols[Number(event.target.value)] // "Go to..." has no value, and Number('') is 0
    setRange(symbol ? { start: symbol.start_line, end: symbol.end_line } : null)
  }

  const lines = file?.text?.replace(/\n$/, '').split('\n') ?? []
  const inFinding = (number) => findings.some(({ start, end }) => number >= start && number <= end)
  return (
    <section aria-label={`Contents of ${path}`} className="code-view">
      <header>
        <div className="code-title">
          <button
            ref={back}
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Close this file"
            title="Close this file (Escape)"
          >
            <ArrowLeft aria-hidden="true" size={18} />
          </button>
          <h2>{path}</h2>
          {file && file.symbols.length > 0 && (
            <select key={path} aria-label="Go to a function or class" defaultValue="" onChange={jump}>
              <option value="">Go to...</option>
              {file.symbols.map((symbol, index) => (
                <option key={index} value={index}>
                  {`${symbol.qualname} (${symbol.start_line}-${symbol.end_line})`}
                </option>
              ))}
            </select>
          )}
        </div>
        {file?.note && <p>{file.note}</p>}
        {file && file.reasons.length > 0 && <p className="muted">Ranked as: {file.reasons.join('; ')}</p>}
        {file?.problem && <p className="problem">This file {file.problem}, so some functions may be missing.</p>}
        {findings.length > 0 && (
          <ul aria-label="Findings in this file" className="code-findings">
            {findings.map((finding) => (
              <li key={finding.id} className={`finding-${finding.severity}`}>
                <button type="button" onClick={() => setRange({ start: finding.start, end: finding.end })}>
                  <span className="finding-severity">{SEVERITY[finding.severity]}</span> {finding.title}
                  <code>{linesOf(placeOf(finding))}</code>
                </button>
              </li>
            ))}
          </ul>
        )}
      </header>

      {error && (
        <p role="alert" className="code-message problem">
          {error}
        </p>
      )}
      {!error && !file && <p className="code-message muted">Loading the file</p>}
      {file?.skip_reason && <p className="code-message">Skipped: {file.skip_reason}. Its contents were not read.</p>}
      {file && !file.skip_reason && file.text === '' && <p className="code-message">This file is empty.</p>}
      {file?.text && (
        <div className="code-lines" tabIndex={0} role="group" aria-label="Code">
          <table>
            <tbody>
              {lines.map((line, index) => {
                const number = index + 1
                const marked = range !== null && number >= range.start && number <= range.end
                return (
                  <tr
                    key={number}
                    ref={number === range?.start ? firstLine : null}
                    className={`${marked ? 'marked' : ''} ${inFinding(number) ? 'in-finding' : ''}`}
                  >
                    <td>{number}</td>
                    <td>{line}</td>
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
