// The file tree and the chat. On a wide screen they stand beside the report, on a small one they slide in as drawers.
import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'

// `docked` stands beside the report. Otherwise it is a drawer, and only a drawer can be closed.
export default function SidePanel({ label, side, docked, open, onClose, children }) {
  const drawer = useRef(null)

  useEffect(() => {
    const box = drawer.current
    if (!box) return
    // showModal keeps the keyboard inside, closes with Escape and gives the focus back afterwards.
    if (open && !box.open) box.showModal()
    if (!open && box.open) box.close()
  }, [open, docked])

  if (docked) {
    return (
      <aside aria-label={label} className={`side side-${side}`}>
        {children}
      </aside>
    )
  }
  return (
    <dialog
      ref={drawer}
      aria-label={label}
      className={`side drawer drawer-${side}`}
      onClose={onClose}
      onClick={(event) => event.target === drawer.current && onClose()} // a click beside the drawer
    >
      <button type="button" className="icon-button drawer-close" onClick={onClose} aria-label={`Close: ${label}`}>
        <X aria-hidden="true" size={18} />
      </button>
      {children}
    </dialog>
  )
}
