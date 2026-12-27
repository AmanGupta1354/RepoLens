// A link from a statement to the code that supports it. The accent marks the one that is open now.

export const sameSource = (a, b) => Boolean(a && b) && a.path === b.path && a.start === b.start && a.end === b.end

const lines = ({ start, end }) => (!start ? '' : start === end ? `:${start}` : `:${start}-${end}`)
const words = ({ path, start, end }) => (!start ? path : start === end ? `${path}, line ${start}` : `${path}, lines ${start} to ${end}`)

// The last two parts are enough to recognise a file. The full path is in the tooltip.
const shortPath = (path) => path.split('/').slice(-2).join('/')

export function SourceLink({ source, number, active, onOpen, full = false }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(source)}
      title={source.path + lines(source)}
      aria-pressed={active}
      className={`relative min-h-7 rounded-sm px-1 text-left font-mono text-xs break-all underline decoration-line-dark underline-offset-4 hover:decoration-primary ${
        active ? 'bg-accent text-ink' : 'text-primary'
      }`}
    >
      <span className="sr-only">Open</span>{' '}
      {number && `${number}. `}
      {(full ? source.path : shortPath(source.path)) + lines(source)}
    </button>
  )
}

export function SourceNumber({ source, number, active, onOpen }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(source)}
      title={source.path + lines(source)}
      aria-label={`Source ${number}: open ${words(source)}`}
      aria-pressed={active}
      className={`mx-0.5 inline-block min-w-5 rounded-sm px-1 text-center align-baseline font-mono text-xs leading-5 ${
        active ? 'bg-accent text-ink' : 'bg-line text-primary hover:bg-line-dark/60'
      }`}
    >
      {number}
    </button>
  )
}
