// The report: file tree on the left, the chosen tab in the middle, the chat on the right. It does not know where its data
// comes from, so a live analysis and the saved sample use the same page.
import { FolderTree, MessageSquareText } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { isFinished } from '../api.js'
import Logo from '../components/Logo.jsx'
import ThemeSwitch from '../components/ThemeSwitch.jsx'
import { countByFile, openFindings, wholeFile } from '../places.js'
import '../styles/report.css'
import { useMedia } from '../useMedia.js'
import ArchitectureTab from './ArchitectureTab.jsx'
import ChatPanel from './ChatPanel.jsx'
import CodeView from './CodeView.jsx'
import ExplanationTab from './ExplanationTab.jsx'
import FileTree from './FileTree.jsx'
import ReviewTab from './ReviewTab.jsx'
import SidePanel from './SidePanel.jsx'
import SummaryTab from './SummaryTab.jsx'
import Tabs from './Tabs.jsx'

const TABS = ['summary', 'architecture', 'explanation', 'review']

export default function ReportView({ analysis, loadFile, chat, actions, notices }) {
  const [params, setParams] = useSearchParams()
  const [open, setOpen] = useState(null) // the code on show
  const [filter, setFilter] = useState(null) // the review shows only this file
  const [drawer, setDrawer] = useState(null)
  const opener = useRef(null) // what was selected to open the code
  const middle = useRef(null)
  const treeDocked = useMedia('(min-width: 900px)')
  const chatDocked = useMedia('(min-width: 1200px)')

  const tab = TABS.includes(params.get('tab') ?? '') ? params.get('tab') : TABS[0]
  const [visited, setVisited] = useState([]) // a tab is built on its first visit and then kept, with its position
  useEffect(() => setVisited((tabs) => (tabs.includes(tab) ? tabs : [...tabs, tab])), [tab])

  const findings = useMemo(() => openFindings(analysis.review), [analysis.review])
  const counts = useMemo(() => countByFile(findings), [findings])

  const openCode = useCallback((place) => {
    opener.current = document.activeElement
    setDrawer(null)
    setOpen(place)
  }, [])
  const closeCode = useCallback(() => setOpen(null), [])

  // After the code is closed, the keyboard goes on where it was. That place can be gone, for example in a closed drawer.
  useEffect(() => {
    if (open || !opener.current) return
    opener.current.focus()
    if (document.activeElement === document.body) middle.current.focus()
    opener.current = null
  }, [open])

  function choose(next) {
    opener.current = null
    setOpen(null)
    setParams({ tab: next }, { replace: true })
  }

  function showFindings(path) {
    setFilter(path)
    setDrawer(null)
    choose('review')
  }

  const { status, stages, owner, name, commit_sha: commit } = analysis
  const running = !isFinished(status)
  const stage = (wanted) => stages.find((item) => item.name === wanted)
  const shared = { running, open, onOpen: openCode }
  const content = {
    summary: <SummaryTab summary={analysis.summary} stage={stage('summary')} {...shared} />,
    architecture: (
      <ArchitectureTab
        diagram={analysis.architecture}
        counts={counts}
        stage={stage('architecture')}
        onShowFindings={showFindings}
        {...shared}
      />
    ),
    explanation: (
      <ExplanationTab explanation={analysis.explanation} files={analysis.files} stage={stage('explanation')} {...shared} />
    ),
    review: (
      <ReviewTab
        review={analysis.review}
        stage={stage('review')}
        checkStage={stage('verify')}
        file={filter}
        onShowAll={() => setFilter(null)}
        {...shared}
      />
    ),
  }

  return (
    <div className="report">
      <header className="report-top">
        <Logo />
        <div className="report-title">
          <h1>
            {owner}/<wbr />
            {name}
          </h1>
          <p className="muted small">
            Commit <a href={`https://github.com/${owner}/${name}/tree/${commit}`}>{commit.slice(0, 7)}</a>
          </p>
        </div>
        <div className="report-actions">{actions}</div>
        <ThemeSwitch />
      </header>
      <section className="report-notices" aria-label="About this report">
        {notices}
      </section>

      <div className="report-columns">
        <SidePanel label="Files" side="left" docked={treeDocked} open={drawer === 'files'} onClose={() => setDrawer(null)}>
          <FileTree
            files={analysis.files}
            counts={counts}
            selected={open?.path ?? null}
            onSelect={(path) => openCode(wholeFile(path))}
            onShowFindings={showFindings}
          />
        </SidePanel>

        <main id="main" ref={middle} tabIndex={-1} className="middle">
          <Tabs
            tabs={[
              { key: 'summary', label: 'Summary' },
              { key: 'architecture', label: 'Architecture' },
              { key: 'explanation', label: 'Explanation' },
              { key: 'review', label: 'Review', number: analysis.review ? findings.length : undefined },
            ]}
            selected={tab}
            onSelect={choose}
          />
          <div className="middle-body">
            {TABS.map((key) => (
              <div
                key={key}
                id={`panel-${key}`}
                role="tabpanel"
                aria-labelledby={`tab-${key}`}
                hidden={tab !== key}
                inert={open !== null}
                className="panel"
              >
                {(tab === key || visited.includes(key)) && content[key]}
              </div>
            ))}
            {open && (
              <CodeView
                target={open}
                findings={findings.filter((finding) => finding.path === open.path)}
                loadFile={loadFile}
                onClose={closeCode}
              />
            )}
          </div>
        </main>

        <SidePanel
          label="Ask this repo"
          side="right"
          docked={chatDocked}
          open={drawer === 'chat'}
          onClose={() => setDrawer(null)}
        >
          <ChatPanel chat={chat} open={open} onOpen={openCode} />
        </SidePanel>
      </div>

      {(!treeDocked || !chatDocked) && (
        <div className="report-bar">
          {!treeDocked && (
            <button type="button" className="button" onClick={() => setDrawer('files')}>
              <FolderTree aria-hidden="true" size={18} /> Files
            </button>
          )}
          <button type="button" className="button" onClick={() => setDrawer('chat')}>
            <MessageSquareText aria-hidden="true" size={18} /> Ask this repo
          </button>
        </div>
      )}
    </div>
  )
}
