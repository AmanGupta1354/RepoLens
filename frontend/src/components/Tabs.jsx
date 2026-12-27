import { useRef } from 'react'

// Follows the usual tab pattern: Tab reaches the active tab, and the arrow keys move between tabs.
export default function Tabs({ tabs, selected, onSelect }) {
  const buttons = useRef({})

  function onKeyDown(event) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step) return
    const place = tabs.findIndex(([key]) => key === selected)
    const [next] = tabs[(place + step + tabs.length) % tabs.length]
    onSelect(next)
    buttons.current[next].focus()
  }

  return (
    <div role="tablist" aria-label="Results" onKeyDown={onKeyDown} className="flex gap-3 overflow-x-auto overflow-y-hidden border-b border-line px-4 text-sm sm:gap-6 sm:px-6 sm:text-base">
      {tabs.map(([key, label]) => (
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
          className={`min-h-11 shrink-0 border-b-2 ${
            selected === key ? 'border-primary font-semibold' : 'border-transparent text-secondary-dark hover:text-ink'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}
