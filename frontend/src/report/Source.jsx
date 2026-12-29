// A link from a statement to the code that supports it. The one that is open now is filled.
import { inWords, linesOf, shortPath } from '../places.js'

export function SourceLink({ source, active, onOpen, number, full = false }) {
  return (
    <button
      type="button"
      className="source"
      onClick={() => onOpen(source)}
      title={source.path + linesOf(source)}
      aria-pressed={active}
    >
      <span className="sr-only">Open</span> {number && `${number}. `}
      {(full ? source.path : shortPath(source.path)) + linesOf(source)}
    </button>
  )
}

export function SourceNumber({ source, active, onOpen, number }) {
  return (
    <button
      type="button"
      className="source-number"
      onClick={() => onOpen(source)}
      title={source.path + linesOf(source)}
      aria-label={`Source ${number}: open ${inWords(source)}`}
      aria-pressed={active}
    >
      {number}
    </button>
  )
}
