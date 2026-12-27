import { ArrowRight } from 'lucide-react'
import { useMemo } from 'react'
import Diagram from './Diagram.jsx'
import { SourceLink, sameSource } from './Source.jsx'

const place = (evidence) => ({ path: evidence.src, start: evidence.line, end: evidence.line })
const words = {
  import: () => 'imports it',
  call: (evidence) => `calls ${evidence.dst_symbol}`,
  http: (evidence) => `requests ${evidence.detail}`,
}

function Legend() {
  return (
    <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-secondary-dark">
      <li className="flex items-center gap-2">
        <span aria-hidden="true" className="w-8 border-t-2 border-secondary-dark" />
        Solid: the code states this link
      </li>
      <li className="flex items-center gap-2">
        <span aria-hidden="true" className="w-8 border-t-2 border-dashed border-secondary-dark" />
        Dashed: likely, matched by name only
      </li>
    </ul>
  )
}

export default function Architecture({ diagram, stage, running, open, onOpen }) {
  // The boxes and arrows that belong to the code on show, as F1 or F1_F2.
  const highlighted = useMemo(() => {
    if (!diagram || !open) return []
    const nodes = diagram.nodes.filter((node) => node.path === open.path && !open.start).map((node) => node.id)
    const arrows = diagram.arrows.filter((arrow) => arrow.evidence.some((item) => sameSource(place(item), open)))
    return [...nodes, ...arrows.map((arrow) => `${arrow.source}_${arrow.target}`)]
  }, [diagram, open])

  if (!diagram) {
    if (running && stage?.status !== 'failed' && stage?.status !== 'done') {
      return (
        <p className="p-6 text-secondary-dark" role="status">
          Choosing the main parts. Free models can take a few minutes. The other tabs already work.
        </p>
      )
    }
    return (
      <div className="max-w-prose p-6">
        <p className="font-semibold">{stage?.status === 'done' ? 'There is no diagram for this repository.' : 'The diagram could not be made.'}</p>
        <p className="mt-1 text-sm break-words text-secondary-dark">{stage?.detail}</p>
      </div>
    )
  }

  const nodes = Object.fromEntries(diagram.nodes.map((node) => [node.id, node]))
  const openArrow = (source, target) => {
    const arrow = diagram.arrows.find((item) => item.source === source && item.target === target)
    if (arrow) onOpen(place(arrow.evidence[0]))
  }
  return (
    <div className="@container px-6 pt-5 pb-12">
      <p className="max-w-prose text-sm text-secondary-dark">
        Every arrow is backed by an import, call or HTTP request that RepoLens found in the code. An AI model chose the parts and
        wrote the words, so check those against the code: select a box or an arrow to read it.
      </p>
      <Legend />
      <Diagram
        text={diagram.mermaid}
        label={`Architecture diagram with ${diagram.nodes.length} files and ${diagram.arrows.length} connections, listed below`}
        highlighted={highlighted}
        onSelectNode={(id) => onOpen({ path: nodes[id].path, start: null, end: null })}
        onSelectArrow={openArrow}
      />

      <section aria-labelledby="connections" className="mt-6 border-t border-line pt-5">
        <h2 id="connections" className="mb-1 text-lg font-semibold">Connections and where they are in the code</h2>
        <ul>
          {diagram.arrows.map((arrow) => (
            <li key={`${arrow.source}-${arrow.target}`} className="grid gap-x-8 gap-y-1 py-2.5 @2xl:grid-cols-2">
              <div>
                <p className="flex flex-wrap items-center gap-x-2 font-semibold">
                  {nodes[arrow.source].label}
                  <ArrowRight size={16} aria-label="uses" className="shrink-0 text-secondary-dark" />
                  {nodes[arrow.target].label}
                </p>
                <p className="text-sm text-secondary-dark">
                  {arrow.label}
                  {!arrow.exact && `${arrow.label ? '. ' : ''}Likely, matched by name only`}
                </p>
              </div>
              <ul>
                {arrow.evidence.map((item, index) => (
                  <li key={index} className="flex flex-wrap items-baseline gap-x-2 text-sm">
                    <SourceLink source={place(item)} active={sameSource(place(item), open)} onOpen={onOpen} />
                    <span className="min-w-0 break-words text-secondary-dark">{words[item.kind](item)}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
