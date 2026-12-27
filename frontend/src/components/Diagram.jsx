// Draws Mermaid text as a picture. The backend has already made every label harmless. Mermaid's
// strict mode and DOMPurify are the second and third checks.
import DOMPurify from 'dompurify'
import { ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

const MERMAID = {
  startOnLoad: false,
  securityLevel: 'strict',
  theme: 'base', // the colours are in index.css
  fontFamily: "'IBM Plex Sans', system-ui, sans-serif",
  themeVariables: { fontSize: '14px' },
  flowchart: { useMaxWidth: false, nodeSpacing: 32, rankSpacing: 36, wrappingWidth: 190 },
}
const ONLY_SHAPES = { USE_PROFILES: { svg: true }, FORBID_TAGS: ['a', 'image', 'style', 'foreignObject'] }

export async function draw(text) {
  const { default: mermaid } = await import('mermaid') // large, so it is downloaded only when needed
  mermaid.initialize(MERMAID)
  await document.fonts?.ready // Mermaid measures the text to size the boxes
  const { svg, width } = await mermaid.render('architecture-diagram', text)
  return { svg: DOMPurify.sanitize(svg, ONLY_SHAPES), width }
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

// Mermaid marks a box with data-id="F1", and an arrow and its label with data-id="L_F1_F2_0".
export default function Diagram({ text, label, highlighted, onSelectNode, onSelectArrow }) {
  const [picture, setPicture] = useState(null)
  const [failed, setFailed] = useState(false)
  const [scale, setScale] = useState(1)
  const frame = useRef(null)

  useEffect(() => {
    let current = true
    setFailed(false)
    draw(text)
      .then((result) => {
        if (!current) return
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
    const boxes = [...frame.current.querySelectorAll('.node')].sort((a, b) => top(a) - top(b))
    if (boxes.length) bringIntoView(frame.current, boxes[0]) // start where the diagram starts
  }, [picture])

  useEffect(() => {
    if (!frame.current) return
    frame.current.querySelectorAll('[data-id]').forEach((element) => {
      const id = element.getAttribute('data-id')
      element.toggleAttribute('data-open', highlighted.some((name) => id === name || id.startsWith(`L_${name}_`)))
    })
    const selected = frame.current.querySelector(':is(.node, .edgeLabel)[data-open]')
    if (selected) bringIntoView(frame.current, selected) // the code pane has just made the diagram narrower
  }, [picture, highlighted])

  function onClick(event) {
    const id = event.target.closest('[data-id]')?.getAttribute('data-id') ?? ''
    const arrow = id.match(/^L_(F\d+)_(F\d+)_/)
    if (arrow) onSelectArrow(arrow[1], arrow[2])
    else if (/^F\d+$/.test(id)) onSelectNode(id)
  }

  if (failed) return <p role="alert" className="py-6 text-danger">Your browser could not draw the diagram. The connections are listed below.</p>
  const button = 'flex min-h-11 items-center gap-1.5 text-sm font-semibold text-primary hover:underline'
  return (
    <>
      <div className="flex flex-wrap gap-x-5">
        <button type="button" onClick={() => setScale(limit(scale / STEP))} className={button}>
          <ZoomOut size={16} aria-hidden="true" /> Zoom out
        </button>
        <button type="button" onClick={() => setScale(limit(scale * STEP))} className={button}>
          <ZoomIn size={16} aria-hidden="true" /> Zoom in
        </button>
        <button type="button" onClick={() => setScale(limit(frame.current.clientWidth / picture.width))} disabled={!picture} className={button}>
          Fit to width
        </button>
      </div>
      {/* Clicking is a shortcut. The list of connections offers the same links to keyboards and screen readers. */}
      <div ref={frame} className="overflow-x-auto pb-3" tabIndex={0} role="group" aria-label="Diagram, scrolls sideways">
        {picture ? (
          <div
            role="img"
            aria-label={label}
            onClick={onClick}
            className="diagram mx-auto"
            style={{ width: picture.width * scale }}
            dangerouslySetInnerHTML={{ __html: picture.svg }}
          />
        ) : (
          <p role="status" className="py-6 text-secondary-dark">Drawing the diagram...</p>
        )}
      </div>
    </>
  )
}
