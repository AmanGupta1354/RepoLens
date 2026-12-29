import { ArrowRight } from 'lucide-react'
import { useMemo } from 'react'
import { count, lineOf, samePlace, wholeFile } from '../places.js'
import Diagram from './Diagram.jsx'
import Page, { Missing, Section } from './Page.jsx'
import { SourceLink } from './Source.jsx'

const placeOf = (evidence) => lineOf(evidence.src, evidence.line)

function reasonOf({ kind, dst_symbol, detail }) {
  if (kind === 'import') return 'imports it'
  return kind === 'call' ? `calls ${dst_symbol}` : `requests ${detail}`
}

// `counts` holds the number of findings of each file.
export default function ArchitectureTab({ diagram, counts, stage, running, open, onOpen, onShowFindings }) {
  // The boxes and arrows that belong to the code on show, as F1 or F1_F2.
  const highlighted = useMemo(() => {
    if (!diagram || !open) return []
    const nodes = diagram.nodes.filter((node) => node.path === open.path && !open.start).map((node) => node.id)
    const arrows = diagram.arrows.filter((arrow) => arrow.evidence.some((item) => samePlace(placeOf(item), open)))
    return [...nodes, ...arrows.map((arrow) => `${arrow.source}_${arrow.target}`)]
  }, [diagram, open])
  const affected = useMemo(() => diagram?.nodes.filter((node) => counts.has(node.path)) ?? [], [diagram, counts])
  const affectedIds = useMemo(() => affected.map((node) => node.id), [affected])

  if (!diagram) {
    if (running && stage?.status !== 'failed' && stage?.status !== 'done') {
      return <Missing waiting="Choosing the main parts. Free models can take a few minutes. The other tabs already work." />
    }
    const title = stage?.status === 'done' ? 'There is no diagram for this repository.' : 'The diagram could not be made.'
    return <Missing title={title} detail={stage?.detail} />
  }

  const nodes = Object.fromEntries(diagram.nodes.map((node) => [node.id, node]))
  function openArrow(source, target) {
    const arrow = diagram.arrows.find((item) => item.source === source && item.target === target)
    if (arrow) onOpen(placeOf(arrow.evidence[0]))
  }
  const sections = [
    { id: 'map-diagram', title: 'Diagram' },
    ...(affected.length > 0 ? [{ id: 'map-findings', title: 'Parts with findings' }] : []),
    { id: 'map-connections', title: 'Connections' },
  ]
  return (
    <Page sections={sections}>
      <section id="map-diagram" aria-label="Diagram" tabIndex={-1} className="section">
        <Diagram
          text={diagram.mermaid}
          label={`Architecture diagram with ${diagram.nodes.length} files and ${diagram.arrows.length} connections, listed below`}
          highlighted={highlighted}
          affected={affectedIds}
          onSelectNode={(id) => onOpen(wholeFile(nodes[id].path))}
          onSelectArrow={openArrow}
        >
          <ul className="legend">
            <li>
              <span className="legend-line" aria-hidden="true" /> The code states this link
            </li>
            <li>
              <span className="legend-line legend-dashed" aria-hidden="true" /> Likely, matched by name only
            </li>
            {affected.length > 0 && (
              <li>
                <span className="legend-box" aria-hidden="true" /> Has findings
              </li>
            )}
          </ul>
        </Diagram>
        <p className="prose muted small">
          Select a box or an arrow to read its code. Every arrow is an import, a call or a request that RepoLens found in the code.
          An AI model chose the parts and wrote the words.
        </p>
      </section>

      {affected.length > 0 && (
        <Section id="map-findings" title="Parts with findings">
          <ul className="affected">
            {affected.map((node) => (
              <li key={node.id}>
                <span>{node.label}</span>
                <SourceLink source={wholeFile(node.path)} active={open?.path === node.path && !open.start} onOpen={onOpen} />
                <button type="button" className="link small" onClick={() => onShowFindings(node.path)}>
                  Show {count(counts.get(node.path), 'finding')}
                </button>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section id="map-connections" title="Connections">
        <ul className="connections">
          {diagram.arrows.map((arrow) => (
            <li key={`${arrow.source}-${arrow.target}`}>
              <div>
                <p className="connection-name">
                  {nodes[arrow.source].label}
                  <ArrowRight size={16} aria-label="uses" />
                  {nodes[arrow.target].label}
                </p>
                <p className="muted small">
                  {arrow.label}
                  {!arrow.exact && `${arrow.label ? '. ' : ''}Likely, matched by name only`}
                </p>
              </div>
              <ul>
                {arrow.evidence.map((item, index) => (
                  <li key={index} className="small">
                    <SourceLink source={placeOf(item)} active={samePlace(placeOf(item), open)} onOpen={onOpen} />
                    <span className="muted breakable">{reasonOf(item)}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </Section>
    </Page>
  )
}
