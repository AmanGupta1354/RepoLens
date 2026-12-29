// A long page with an index of its sections. The index stands beside the text, or folds into a menu when there is no room.
import { ChevronDown, List } from 'lucide-react'
import { useRef, useState } from 'react'

// Below this distance from the top, a section counts as the one being read.
const READING_LINE = 90

const isAt = (section, id) => section.id === id || section.parts?.some((part) => part.id === id)

// `sections` are {id, title, parts}. Each id belongs to an element among the children.
export default function Page({ sections, children }) {
  const box = useRef(null)
  const jumped = useRef(false)
  const [reading, setReading] = useState(null)
  const [open, setOpen] = useState(false)
  const active = sections.find((section) => isAt(section, reading)) ?? sections[0]

  function onScroll() {
    const page = box.current
    if (jumped.current) {
      jumped.current = false // this scroll came from a click, and the click has already marked its section
      return
    }
    const { top, bottom } = page.getBoundingClientRect()
    const ids = sections.flatMap((section) => [section.id, ...(section.parts ?? []).map((part) => part.id)])
    const atEnd = page.scrollTop > 0 && page.scrollTop + bottom - top >= page.scrollHeight - 2
    const passed = ids.filter(
      (id) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <= top + READING_LINE,
    )
    setReading((atEnd ? ids.at(-1) : (passed.at(-1) ?? ids[0])) ?? null)
  }

  function jump(id) {
    const before = box.current.scrollTop
    const target = document.getElementById(id)
    setReading(id)
    setOpen(false)
    target?.scrollIntoView?.({ block: 'start' })
    target?.focus({ preventScroll: true }) // so the keyboard and screen readers continue from there
    jumped.current = box.current.scrollTop !== before
  }

  const entry = ({ id, title }, isActive) => (
    <button type="button" onClick={() => jump(id)} aria-current={isActive ? 'location' : undefined} title={title}>
      {title}
    </button>
  )

  return (
    <div ref={box} onScroll={onScroll} className="page">
      <div className="page-columns">
        <nav aria-label="On this page" className="page-index">
          <button type="button" className="page-menu" onClick={() => setOpen(!open)} aria-expanded={open}>
            <List aria-hidden="true" size={16} />
            Contents
            <span>{active?.title}</span>
            <ChevronDown aria-hidden="true" size={16} className={open ? 'upside-down' : ''} />
          </button>
          <ol className={open ? 'page-entries page-entries-open' : 'page-entries'}>
            {sections.map((section) => (
              <li key={section.id}>
                {entry(section, section.id === (reading ?? active?.id))}
                {section === active && section.parts && section.parts.length > 0 && (
                  <ol>
                    {section.parts.map((part) => (
                      <li key={part.id}>{entry(part, part.id === reading)}</li>
                    ))}
                  </ol>
                )}
              </li>
            ))}
          </ol>
        </nav>
        <div className="page-text">{children}</div>
      </div>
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
  return (
    <div className="missing">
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
