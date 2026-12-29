// A long page. The index of its sections stands in the left column of the report, or in a drawer on a small screen.
import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

// Below this distance from the top, a section counts as the one being read.
const READING_LINE = 90

const isAt = (section, id) => section.id === id || section.parts?.some((part) => part.id === id)

// `box` is the element for the index, or null while this page is hidden. `onJump` uncovers the page before a jump.
export const IndexContext = createContext({ box: null, onJump: () => {} })

// `sections` are {id, title, parts}. Each id belongs to an element among the children.
export default function Page({ sections, children }) {
  const { box, onJump } = useContext(IndexContext)
  const page = useRef(null)
  const index = useRef(null)
  const jumped = useRef(false)
  const [reading, setReading] = useState(null)
  const active = sections.find((section) => isAt(section, reading)) ?? sections[0]

  // The index can be longer than its column, so it moves along with the text.
  useEffect(() => {
    if (reading) index.current?.querySelector('[aria-current]')?.scrollIntoView?.({ block: 'nearest' })
  }, [reading])

  function onScroll() {
    if (jumped.current) {
      jumped.current = false // this scroll came from a click, and the click has already marked its section
      return
    }
    const { scrollTop, scrollHeight } = page.current
    const { top, bottom } = page.current.getBoundingClientRect()
    const ids = sections.flatMap((section) => [section.id, ...(section.parts ?? []).map((part) => part.id)])
    const atEnd = scrollTop > 0 && scrollTop + bottom - top >= scrollHeight - 2
    const passed = ids.filter(
      (id) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <= top + READING_LINE,
    )
    setReading((atEnd ? ids.at(-1) : (passed.at(-1) ?? ids[0])) ?? null)
  }

  function jump(id) {
    onJump()
    const before = page.current.scrollTop
    const target = document.getElementById(id)
    setReading(id)
    target?.scrollIntoView?.({ block: 'start' })
    target?.focus({ preventScroll: true }) // so the keyboard and screen readers continue from there
    jumped.current = page.current.scrollTop !== before
  }

  const entry = ({ id, title }, isActive) => (
    <button type="button" onClick={() => jump(id)} aria-current={isActive ? 'location' : undefined} title={title}>
      {title}
    </button>
  )

  return (
    <div ref={page} onScroll={onScroll} className="page">
      {box &&
        createPortal(
          <nav ref={index} aria-label="On this page" className="page-index">
            <ol>
              {sections.map((section) => (
                <li key={section.id}>
                  {entry(section, section.id === (reading ?? active?.id))}
                  {section === active && section.parts?.length > 0 && (
                    <ol>
                      {section.parts.map((part) => (
                        <li key={part.id}>{entry(part, part.id === reading)}</li>
                      ))}
                    </ol>
                  )}
                </li>
              ))}
            </ol>
          </nav>,
          box,
        )}
      <div className="page-text">{children}</div>
    </div>
  )
}

export function Section({ id, title, children }) {
  return (
    <section id={id} tabIndex={-1} className="section">
      <h2>{title}</h2>
      {children}
    </section>
  )
}

// Shown instead of a page while its part of the analysis is missing.
export function Missing({ waiting, title, detail }) {
  const { box } = useContext(IndexContext)
  return (
    <div className="missing">
      {box && createPortal(<p className="page-index-empty muted small">The contents of this tab appear here.</p>, box)}
      {waiting ? (
        <p role="status">{waiting}</p>
      ) : (
        <>
          <h2>{title}</h2>
          <p className="muted breakable">{detail}</p>
        </>
      )}
    </div>
  )
}
