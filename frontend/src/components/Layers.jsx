// The picture on the start page: files, map and findings of one real analysis, with one finding traced through all three.
import repolens from '../data/repolens.json'

const { finding, others, files, nodes, links } = repolens.picture
const nameOf = (path) => path.split('/').slice(-2).join('/')
const COLOUR = { high: 'var(--coral)', medium: 'var(--amber)', low: 'var(--muted)' }

// Free places on the map, in percent. The first one is where the line goes through, so it belongs to the traced file.
const PLACES = [
  [6, 75.5],
  [55, 77],
  [6, 52],
  [55, 55],
  [6, 28],
  [55, 32],
  [6, 6],
]
const centre = (index) => ({ x: PLACES[index][0] + 19.5, y: PLACES[index][1] + 6.5 })
const level = (number) => ({ '--level': number })

// The traced file is the second row from the front, because the line goes through there.
const rows = files.slice(1)
rows.splice(7, 0, files[0])

function Files() {
  return (
    <ul>
      {rows.map((path) => (
        <li key={path} className={path === finding.path ? 'traced' : ''}>
          {nameOf(path)}
        </li>
      ))}
    </ul>
  )
}

function Map() {
  return (
    <>
      <svg viewBox="0 0 100 100">
        {links.map(([a, b]) => (
          <line key={`${a}-${b}`} x1={centre(a).x} y1={centre(a).y} x2={centre(b).x} y2={centre(b).y} />
        ))}
      </svg>
      <ul>
        {nodes.map((node, index) => (
          <li
            key={node.path}
            className={index === 0 ? 'traced' : ''}
            style={{ left: `${PLACES[index][0]}%`, top: `${PLACES[index][1]}%` }}
          >
            {node.label}
          </li>
        ))}
      </ul>
    </>
  )
}

function Findings() {
  const all = [...others, finding]
  return (
    <ul>
      {all.map((one, index) => (
        <li
          key={`${one.path}:${one.start}`}
          className={one === finding ? 'traced' : ''}
          style={{ top: `${77 - (all.length - 1 - index) * 23}%`, '--severity': COLOUR[one.severity] }}
        >
          {one.title}
          <span>
            {nameOf(one.path)}:{one.start}
          </span>
        </li>
      ))}
    </ul>
  )
}

export default function Layers() {
  return (
    <div
      className="layers"
      role="img"
      aria-label={`Three layers from a real analysis of RepoLens itself: your files, the architecture map and the checked findings. A line traces one finding, "${finding.title}", from ${finding.path} through the map to the review.`}
    >
      <div className="layers-stage" aria-hidden="true">
        {[
          ['files', 'Your files', <Files key="files" />],
          ['map', 'Architecture map', <Map key="map" />],
          ['findings', 'Checked findings', <Findings key="findings" />],
        ].map(([key, name, content], index) => (
          <figure key={key} className={`layer layer-${key}`} style={level(index)}>
            <div>{content}</div>
            <figcaption>{name}</figcaption>
          </figure>
        ))}
        <div className="trace" style={level(0)} />
        <div className="trace" style={level(1)} />
        <div className="beam" />
      </div>
    </div>
  )
}
