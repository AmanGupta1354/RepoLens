import { useRef } from 'react'

// Follows the usual tab pattern: the Tab key reaches the active tab, and the arrow keys move between tabs.
export default function Tabs({ tabs, selected, onSelect }) {
  const buttons = useRef({})

  function onKeyDown(event) {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    const place = tabs.findIndex(({ key }) => key === selected)
    const { key } = tabs[(place + step + tabs.length) % tabs.length]
    onSelect(key)
    buttons.current[key]?.focus()
  }

  return (
    <div role="tablist" aria-label="Report" onKeyDown={onKeyDown} className="tabs">
      {tabs.map(({ key, label, number }) => (
        <button
          key={key}
          ref={(element) => {
            buttons.current[key] = element
          }}
          type="button"
          role="tab"
          id={`tab-${key}`}
          aria-selected={selected === key}
          aria-controls={`panel-${key}`}
          tabIndex={selected === key ? 0 : -1}
          onClick={() => onSelect(key)}
        >
          {label}
          {number !== undefined && (
            <span className="tab-number">
              {number}
              <span className="sr-only"> {number === 1 ? 'finding' : 'findings'}</span>
            </span>
          )}
        </button>
      ))}
    </div>
  )
}
