import Markdown from 'react-markdown'
import { samePlace } from '../places.js'
import { SourceLink, SourceNumber } from './Source.jsx'

// The server marks checked citations as ⟦1⟧. This turns each mark into a <cite> element.
function markCitations() {
  const visit = (node) => {
    node.children = node.children?.flatMap((child) => {
      if (child.type !== 'text') {
        visit(child)
        return [child]
      }
      return child.value
        .split(/⟦(\d+)⟧/)
        .map((part, index) =>
          index % 2
            ? { type: 'element', tagName: 'cite', properties: { number: part }, children: [] }
            : { type: 'text', value: part },
        )
    })
  }
  return visit
}

export default function Answer({ message, open, onOpen }) {
  const { answer, citations, answered } = message
  if (!answered) return <p className="muted">{answer}</p>

  const components = {
    cite: ({ node }) => {
      const number = Number(node?.properties.number)
      const source = citations[number - 1]
      return source ? <SourceNumber source={source} number={number} active={samePlace(source, open)} onOpen={onOpen} /> : null
    },
  }
  return (
    <>
      {/* No raw HTML, links or images: the text comes from a model that has read a stranger's code. */}
      <div className="answer">
        <Markdown rehypePlugins={[markCitations]} disallowedElements={['a', 'img']} unwrapDisallowed components={components}>
          {answer}
        </Markdown>
      </div>
      <ol aria-label="Sources" className="answer-sources">
        {citations.map((source, index) => (
          <li key={index}>
            <SourceLink source={source} number={index + 1} active={samePlace(source, open)} onOpen={onOpen} />
          </li>
        ))}
      </ol>
    </>
  )
}
