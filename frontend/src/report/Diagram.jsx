// Draws Mermaid text as a picture. The backend has already made every label harmless. Mermaid's strict mode and
// DOMPurify are the second and third checks. The result goes into the page as checked elements, never as HTML text.
import DOMPurify from 'dompurify'
import { Maximize2, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

const FONT = "'Instrument Sans Variable', system-ui, sans-serif"
const MERMAID = {
  startOnLoad: false,
  securityLevel: 'strict',
  theme: 'base', // the colours are in report.css
  fontFamily: FONT,
  themeVariables: { fontSize: '14px' },
  flowchart: { useMaxWidth: false, nodeSpacing: 32, rankSpacing: 36, wrappingWidth: 190 },
}

export async function draw(text) {
  const { default: mermaid } = await import('mermaid') // large, so it is downloaded only when needed
  mermaid.initialize(MERMAID)
  await document.fonts?.load(`14px ${FONT}`) // Mermaid measures the text to size the boxes
  const { svg, width } = await mermaid.render('architecture-diagram', text)
  const content = DOMPurify.sanitize(svg, {
    USE_PROFILES: { svg: true },
    FORBID_TAGS: ['a', 'image', 'style', 'foreignObject'],
    RETURN_DOM_FRAGMENT: true,
  })
  if (!content) throw new Error('The drawing was empty')
  return { content, width }
}

const READABLE = 0.8 // below this size the text is too small to read, so the diagram scrolls instead
const STEP = 1.25
const limit = (scale) => Math.min(2, Math.max(0.05, scale))

// Scrolls only sideways, and only if the part is out of sight, so the page never jumps.
function bringIntoView(frame, part) {
  const [inner, outer] = [part.getBoundingClientRect(), frame.getBoundingClientRect()]
  if (inner.left < outer.left || inner.right > outer.right) {
    frame.scrollLeft += inner.left + inner.width / 2 - outer.left - outer.width / 2
  }
}

// `highlighted` are the boxes and arrows of the code that is open, as F1 or F1_F2. `affected` are boxes with findings.
// Mermaid marks a box with data-id="F1", and an arrow and its label with data-id="L_F1_F2_0".
export default function Diagram({ text, label, highlighted, affected, onSelectNode, onSelectArrow, children }) {
  const [picture, setPicture] = useState(null)
  const [failed, setFailed] = useState(false)
  const [scale, setScale] = useState(1)
  const frame = useRef(null)
  const paper = useRef(null)

  useEffect(() => {
    let current = true
    setFailed(false)
    draw(text)
      .then((result) => {
        if (!current) return
        paper.current.replaceChildren(result.content)
        setPicture(result)
        setScale(Math.min(1, Math.max(READABLE, frame.current.clientWidth / result.width)))
      })
      .catch((error) => {
        console.error('The diagram could not be drawn', error)
        if (current) setFailed(true)
      })
    return () => {
      current = false
    }
  }, [text])

  useEffect(() => {
    if (!picture) return
    const top = (box) => box.getBoundingClientRect().top
    const boxes = [...paper.current.querySelectorAll('.node')].sort((a, b) => top(a) - top(b))
    if (boxes.length) bringIntoView(frame.current, boxes[0]) // start where the diagram starts
  }, [picture])

  useEffect(() => {
    paper.current?.querySelectorAll('[data-id]').forEach((element) => {
      const id = element.getAttribute('data-id')
      element.toggleAttribute(
        'data-open',
        highlighted.some((name) => id === name || id.startsWith(`L_${name}_`)),
      )
      element.toggleAttribute('data-affected', affected.includes(id))
    })
  }, [picture, highlighted, affected])

  function onClick(event) {
    const id = event.target.closest('[data-id]')?.getAttribute('data-id') ?? ''
    const arrow = id.match(/^L_(F\d+)_(F\d+)_/)
    if (arrow) onSelectArrow(arrow[1], arrow[2])
    else if (/^F\d+$/.test(id)) onSelectNode(id)
  }

  if (failed) {
    return (
      <p role="alert" className="notice problem">
        Your browser could not draw the diagram. The connections are listed below.
      </p>
    )
  }
  return (
    <div className="diagram">
      <div className="diagram-top">
        {children}
        <div className="diagram-tools">
          <button
            type="button"
            className="icon-button"
            onClick={() => setScale(limit(scale / STEP))}
            aria-label="Zoom out"
            title="Zoom out"
          >
            <ZoomOut size={18} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="icon-button"
            onClick={() => setScale(limit(scale * STEP))}
            aria-label="Zoom in"
            title="Zoom in"
          >
            <ZoomIn size={18} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="icon-button"
            onClick={() => picture && setScale(limit(frame.current.clientWidth / picture.width))}
            aria-label="Fit to width"
            title="Fit to width"
          >
            <Maximize2 size={18} aria-hidden="true" />
          </button>
        </div>
      </div>
      {/* Clicking is a shortcut. The list of connections offers the same links to keyboards and screen readers. */}
      <div ref={frame} className="diagram-frame" tabIndex={0} role="group" aria-label="Diagram, scrolls sideways">
        {!picture && <p role="status">Drawing the diagram</p>}
        <div
          ref={paper}
          role="img"
          aria-label={label}
          hidden={!picture}
          onClick={onClick}
          className="diagram-paper"
          style={{ width: picture ? picture.width * scale : undefined }}
        />
      </div>
    </div>
  )
}
