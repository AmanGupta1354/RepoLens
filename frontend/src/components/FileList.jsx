import { ChevronDown, ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { buildTree } from '../fileTree.js'

function FileButton({ file, label, note, selected, onSelect, indent = 0 }) {
  const active = file.path === selected
  return (
    <button
      type="button"
      onClick={() => onSelect(file.path)}
      aria-current={active ? 'true' : undefined}
      title={file.skip_reason ? `${file.path} (skipped: ${file.skip_reason})` : file.path}
      style={{ paddingLeft: indent * 14 + 26 }}
      className={`block min-h-8 w-full truncate py-1 pr-2 text-left font-mono text-[13px] hover:bg-line/60 ${
        active ? 'bg-primary text-white hover:bg-primary' : file.skip_reason ? 'text-secondary-dark italic' : ''
      }`}
    >
      {label}
      {note && <span className={`line-clamp-2 font-sans whitespace-normal ${active ? '' : 'text-secondary-dark'}`}>{note}</span>}
    </button>
  )
}

function Folder({ node, depth, closed, onToggle, ...rest }) {
  const open = !closed.has(node.path)
  const Chevron = open ? ChevronDown : ChevronRight
  return (
    <li>
      <button
        type="button"
        onClick={() => onToggle(node.path)}
        aria-expanded={open}
        style={{ paddingLeft: depth * 14 + 6 }}
        className="flex min-h-8 w-full items-center gap-1 py-1 pr-2 text-left text-sm font-semibold hover:bg-line/60"
      >
        <Chevron aria-hidden="true" size={16} className="shrink-0" />
        <span className="truncate">{node.name}</span>
      </button>
      {open && <Entries node={node} depth={depth + 1} closed={closed} onToggle={onToggle} {...rest} />}
    </li>
  )
}

function Entries({ node, depth, closed, onToggle, selected, onSelect }) {
  const shared = { selected, onSelect }
  return (
    <ul>
      {node.folders.map((child) => (
        <Folder key={child.path} node={child} depth={depth} closed={closed} onToggle={onToggle} {...shared} />
      ))}
      {node.files.map((file) => (
        <li key={file.path}>
          <FileButton file={file} label={file.name} indent={depth} {...shared} />
        </li>
      ))}
    </ul>
  )
}

export default function FileList({ files, selected, onSelect }) {
  const [view, setView] = useState('folders')
  const [closed, setClosed] = useState(() => new Set())
  const tree = useMemo(() => buildTree(files), [files])
  const ranked = useMemo(() => files.filter((file) => file.file_id), [files]) // the API sends these in rank order

  function toggle(path) {
    const next = new Set(closed)
    if (!next.delete(path)) next.add(path)
    setClosed(next)
  }

  return (
    <nav aria-label="Files" className="flex min-h-0 flex-col">
      <div className="flex gap-4 border-b border-line px-2">
        {[
          ['folders', 'By folder'],
          ['rank', 'By importance'],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={view === key}
            onClick={() => setView(key)}
            className={`-mb-px min-h-11 border-b-2 text-sm ${
              view === key ? 'border-primary font-semibold' : 'border-transparent text-secondary-dark hover:text-ink'
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto py-1">
        {view === 'folders' ? (
          <Entries node={tree} depth={0} closed={closed} onToggle={toggle} selected={selected} onSelect={onSelect} />
        ) : (
          <ol aria-label="Files by importance">
            {ranked.map((file, index) => (
              <li key={file.path}>
                <FileButton file={file} label={`${index + 1}. ${file.path}`} note={file.note} selected={selected} onSelect={onSelect} />
              </li>
            ))}
          </ol>
        )}
      </div>
    </nav>
  )
}
