import { samePlace } from '../places.js'
import { SourceLink } from './Source.jsx'

// What every tab gets: the code that is open now, and a way to open other code.

// `open` is the code on show and `onOpen` opens other code. Every tab gets these two.
// Each statement stands beside the code that supports it, like notes in the margin.
export default function Statement({ id, sources, open, onOpen, children }) {
  return (
    <div id={id} tabIndex={id ? -1 : undefined} className="statement">
      <div className="prose">{children}</div>
      <div className="statement-sources">
        {sources.map((source, index) => (
          <SourceLink key={index} source={source} active={samePlace(source, open)} onOpen={onOpen} />
        ))}
      </div>
    </div>
  )
}
