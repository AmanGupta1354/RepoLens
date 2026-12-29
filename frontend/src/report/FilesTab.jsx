// All files of the repository: the main ones by importance, and everything in its folders. The number beside a file counts
// its findings and opens them.
import { ChevronDown, ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { buildTree, foldersOf } from '../fileTree.js'
import { count } from '../places.js'
import Page, { Section } from './Page.jsx'

const SMALL_REPOSITORY = 40 // files; here all folders start open

function FileRow({ file, label, note, indent = 0, counts, onSelect, onShowFindings }) {
  const findings = counts.get(file.path)
  return (
    <div className="tree-row">
      <button
        type="button"
        className={`tree-file ${file.skip_reason ? 'tree-skipped' : ''}`}
        style={{ paddingLeft: `${indent * 0.85 + 1.6}rem` }}
        onClick={() => onSelect(file.path)}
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

export default function FilesTab({ files, ...shared }) {
  const { counts } = shared
  const [chosen, setChosen] = useState({}) // folders that the reader opened or closed
  const tree = useMemo(() => buildTree(files), [files])
  const ranked = useMemo(() => files.filter((file) => file.file_id), [files]) // the API sends these in rank order
  const onTheWay = useMemo(() => new Set([...counts.keys()].flatMap(foldersOf)), [counts])
  const isOpen = (path) => chosen[path] ?? (files.length <= SMALL_REPOSITORY || !path.includes('/') || onTheWay.has(path))

  const sections = [
    ...(ranked.length > 0 ? [{ id: 'files-main', title: 'Main files' }] : []),
    { id: 'files-all', title: 'All files' },
  ]
  return (
    <Page sections={sections}>
      {ranked.length > 0 && (
        <Section id="files-main" title="Main files">
          <p className="prose muted small">The code files, the most used ones first. Select a file to read it.</p>
          <ol aria-label="Files by importance" className="tree tree-ranked">
            {ranked.map((file, index) => (
              <li key={file.path}>
                <FileRow file={file} label={`${index + 1}. ${file.path}`} note={file.note} {...shared} />
              </li>
            ))}
          </ol>
        </Section>
      )}
      <Section id="files-all" title="All files">
        <div className="tree">
          <Entries
            node={tree}
            depth={0}
            isOpen={isOpen}
            onToggle={(path) => setChosen({ ...chosen, [path]: !isOpen(path) })}
            {...shared}
          />
        </div>
      </Section>
    </Page>
  )
}
