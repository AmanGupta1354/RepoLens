import { ChevronDown, List } from 'lucide-react'
import { useRef, useState } from 'react'

// Below this distance from the top, a section counts as the one being read.
const READING_LINE = 90

const isAt = (section, id) => section.id === id || section.parts?.some((part) => part.id === id)

// A long page with an index of its sections. The index stands beside the text, or folds into a menu when there is no room.
// sections: [{ id, title, parts: [{ id, title }] }]. The ids belong to elements among the children.
export default function Page({ sections, children }) {
  const box = useRef(null)
  const jumped = useRef(false)
  const [reading, setReading] = useState(null)
  const [open, setOpen] = useState(false)
  const active = sections.find((section) => isAt(section, reading)) ?? sections[0]

  function onScroll() {
    if (jumped.current) {
      jumped.current = false // this scroll came from a click, and the click has already marked its section
      return
    }
    const { top, bottom } = box.current.getBoundingClientRect()
    const ids = sections.flatMap((section) => [section.id, ...(section.parts ?? []).map((part) => part.id)])
    const atEnd = box.current.scrollTop > 0 && box.current.scrollTop + bottom - top >= box.current.scrollHeight - 2
    const passed = ids.filter((id) => document.getElementById(id)?.getBoundingClientRect().top <= top + READING_LINE)
    setReading(atEnd ? ids.at(-1) : (passed.at(-1) ?? ids[0]))
  }

  function jump(id) {
    const before = box.current.scrollTop
    const target = document.getElementById(id)
    setReading(id)
    setOpen(false)
    target.scrollIntoView?.({ block: 'start' })
    target.focus({ preventScroll: true }) // so the keyboard and screen readers continue from there
    jumped.current = box.current.scrollTop !== before
  }

  const entry = ({ id, title }, isActive, className) => (
    <button
      type="button"
      onClick={() => jump(id)}
      aria-current={isActive ? 'location' : undefined}
      title={title}
      className={`block min-h-8 w-full border-l-2 py-1.5 pr-4 text-left text-sm break-words focus-visible:-outline-offset-2 ${className} ${
        isActive ? 'border-primary font-semibold text-ink' : 'border-transparent text-secondary-dark hover:border-line-dark hover:text-ink'
      }`}
    >
      <span className="line-clamp-2">{title}</span>
    </button>
  )

  return (
    <div ref={box} onScroll={onScroll} className="page min-h-0 flex-1 overflow-y-auto">
      <div className="@4xl:grid @4xl:grid-cols-[15rem_minmax(0,1fr)]">
        <nav aria-label="On this page" className="sticky top-0 z-[5] self-start border-b border-line bg-paper @4xl:max-h-[100cqh] @4xl:overflow-y-auto @4xl:border-b-0 @4xl:py-5">
          <button
            type="button"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            className="flex min-h-11 w-full items-center gap-2 px-6 text-left text-sm font-semibold text-primary @4xl:hidden"
          >
            <List aria-hidden="true" size={16} className="shrink-0" />
            Contents
            <span className="min-w-0 flex-1 truncate font-normal text-secondary-dark">{active?.title}</span>
            <ChevronDown aria-hidden="true" size={16} className={`shrink-0 transition-transform ${open ? 'rotate-180' : ''}`} />
          </button>
          <ol className={`max-h-[60cqh] overflow-y-auto pb-3 pl-4 @4xl:block @4xl:max-h-none @4xl:overflow-visible @4xl:pb-0 ${open ? '' : 'hidden'}`}>
            {sections.map((section) => (
              <li key={section.id}>
                {entry(section, section.id === (reading ?? active?.id), 'pl-3')}
                {section === active && section.parts?.length > 0 && (
                  <ol>
                    {section.parts.map((part) => (
                      <li key={part.id}>{entry(part, part.id === reading, 'pl-7')}</li>
                    ))}
                  </ol>
                )}
              </li>
            ))}
          </ol>
        </nav>
        <div className="@container min-w-0 px-6 pt-5 pb-12">{children}</div>
      </div>
    </div>
  )
}

// scroll-mt leaves room for the folded index, which stays at the top.
export const TARGET = 'scroll-mt-14 focus:outline-none'

export function Section({ id, title, children }) {
  return (
    <section id={id} tabIndex={-1} className={`mt-8 border-t border-line pt-5 ${TARGET}`}>
      <h2 className="mb-1 text-lg font-semibold break-words">{title}</h2>
      {children}
    </section>
  )
}
