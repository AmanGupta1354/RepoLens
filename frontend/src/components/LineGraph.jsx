import { FILES, LINKS } from '../graph.js'

const PULSE_EVERY = 3 // a third of the links carry a slow pulse, so the drawing stays calm

// A quiet drawing behind the start page: files and the links between them. It stands still if the visitor prefers that.
export default function LineGraph({ className }) {
  const line = ([from, to]) => {
    const [[x1, y1], [x2, y2]] = [FILES[from], FILES[to]]
    return { x1, y1, x2, y2 }
  }
  return (
    <svg aria-hidden="true" viewBox="0 0 600 420" preserveAspectRatio="xMidYMid slice" className={`line-graph ${className}`}>
      {LINKS.map((link, index) => (
        <line key={index} {...line(link)} className="stroke-line" strokeWidth="1.5" />
      ))}
      {LINKS.filter((_, index) => index % PULSE_EVERY === 0).map((link, index) => (
        <line key={index} {...line(link)} pathLength="100" strokeWidth="1.5" className="pulse stroke-secondary" style={{ animationDelay: `${index * 1.7}s` }} />
      ))}
      {FILES.map(([x, y], index) => (
        <circle key={index} cx={x} cy={y} r="4.5" strokeWidth="1.5" className="fill-paper stroke-line-dark" />
      ))}
    </svg>
  )
}
