// All files of the repository. The number beside a file counts its findings and opens them.
import { ChevronDown, ChevronRight } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { buildTree, foldersOf } from '../fileTree.js'
import { count } from '../places.js'

const SMALL_REPOSITORY = 40 // files; here all folders start open

function FileRow({ file, label, note, indent = 0, counts, selected, onSelect, onShowFindings }) {
  const active = file.path === selected
  const findings = counts.get(file.path)
  return (
    <div className={`tree-row ${active ? 'tree-active' : ''}`}>
      <button
        type="button"
        className={`tree-file ${file.skip_reason ? 'tree-skipped' : ''}`}
        style={{ paddingLeft: `${indent * 0.85 + 1.6}rem` }}
        onClick={() => onSelect(file.path)}
        aria-current={active ? 'true' : undefined}
        title={file.skip_reason ? `${file.path} (skipped: ${file.skip_reason})` : file.path}
      >
        {label}
        {note && <span className="tree-note">{note}</span>}
      </button>
      {findings && (
        <button
          type="button"
          className="tree-count"
          onClick={() => onShowFindings(file.path)}
          aria-label={`Show ${count(findings, 'finding')} in ${file.path}`}
        >
          {findings}
        </button>
      )}
    </div>
  )
}

function Entries({ node, depth, ...rest }) {
  const { isOpen, onToggle, counts } = rest
  return (
    <ul>
      {node.folders.map((folder) => {
        const open = isOpen(folder.path)
        const Chevron = open ? ChevronDown : ChevronRight
        const inside = open
          ? 0
          : [...counts].reduce((sum, [path, number]) => sum + (path.startsWith(`${folder.path}/`) ? number : 0), 0)
        return (
          <li key={folder.path}>
            <button
              type="button"
              className="tree-folder"
              style={{ paddingLeft: `${depth * 0.85 + 0.4}rem` }}
              onClick={() => onToggle(folder.path)}
              aria-expanded={open}
            >
              <Chevron aria-hidden="true" size={15} />
              <span>{folder.name}</span>
              {inside > 0 && (
                <span className="tree-inside">
                  {inside}
                  <span className="sr-only"> {inside === 1 ? 'finding' : 'findings'} inside</span>
                </span>
              )}
            </button>
            {open && <Entries node={folder} depth={depth + 1} {...rest} />}
          </li>
        )
      })}
      {node.files.map((file) => (
        <li key={file.path}>
          <FileRow file={file} label={file.name} indent={depth} {...rest} />
        </li>
      ))}
    </ul>
  )
}

export default function FileTree({ files, ...shared }) {
  const { counts, selected } = shared
  const [view, setView] = useState('folders')
  const [chosen, setChosen] = useState({}) // folders that the reader opened or closed
  const list = useRef(null)
  const tree = useMemo(() => buildTree(files), [files])
  const ranked = useMemo(() => files.filter((file) => file.file_id), [files]) // the API sends these in rank order
  const onTheWay = useMemo(() => new Set([...counts.keys()].flatMap(foldersOf)), [counts])

  const isOpen = (path) => chosen[path] ?? (files.length <= SMALL_REPOSITORY || !path.includes('/') || onTheWay.has(path))

  // A citation can open a file in a closed folder. The tree then shows where that file is.
  useEffect(() => {
    if (!selected) return
    setChosen((folders) => ({ ...folders, ...Object.fromEntries(foldersOf(selected).map((path) => [path, true])) }))
  }, [selected])
  useEffect(() => {
    if (selected) list.current?.querySelector('.tree-active')?.scrollIntoView?.({ block: 'nearest' })
  }, [selected, chosen])

  return (
    <nav aria-label="Files" className="tree">
      <div className="tree-views">
        {[
          ['folders', 'By folder'],
          ['rank', 'By importance'],
        ].map(([key, label]) => (
          <button key={key} type="button" aria-pressed={view === key} onClick={() => setView(key)}>
            {label}
          </button>
        ))}
      </div>
      <div ref={list} className="tree-list">
        {view === 'folders' ? (
          <Entries
            node={tree}
            depth={0}
            isOpen={isOpen}
            onToggle={(path) => setChosen({ ...chosen, [path]: !isOpen(path) })}
            {...shared}
          />
        ) : (
          <ol aria-label="Files by importance" className="tree-ranked">
            {ranked.map((file, index) => (
              <li key={file.path}>
                <FileRow file={file} label={`${index + 1}. ${file.path}`} note={file.note} {...shared} />
              </li>
            ))}
          </ol>
        )}
      </div>
    </nav>
  )
}
