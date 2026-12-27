import { ChevronDown, Download } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { FINISHED, followAnalysis, getAnalysis, reportUrl } from '../api.js'
import Architecture from './Architecture.jsx'
import CodePane from './CodePane.jsx'
import Explanation from './Explanation.jsx'
import FileList from './FileList.jsx'
import Overview from './Overview.jsx'
import Progress, { LABELS } from './Progress.jsx'
import QuestionBar from './QuestionBar.jsx'
import Review from './Review.jsx'
import Tabs from './Tabs.jsx'

const TABS = [
  ['overview', 'Overview'],
  ['files', 'Files'],
  ['architecture', 'Architecture'],
  ['explanation', 'Explanation'],
  ['review', 'Review'],
]
const isOver = (stage) => stage.status !== 'waiting' && stage.status !== 'running'
const action = 'inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-primary hover:underline'

export default function Results({ analysisId, onRestart, onRetry }) {
  const [analysis, setAnalysis] = useState(null)
  const [error, setError] = useState(null)
  const [tab, setTab] = useState('overview')
  const [open, setOpen] = useState(null) // the code on show: { path, start, end }
  const [showSteps, setShowSteps] = useState(false)
  const [lost, setLost] = useState(false) // no connection to the server
  const opener = useRef(null) // what was selected to open the code

  useEffect(() => {
    let current = true
    let stop = () => {}
    let newest = 0
    let stagesOver = -1
    async function load() {
      const turn = ++newest
      const result = await getAnalysis(analysisId)
      if (current && turn === newest) setAnalysis(result) // an older, slower answer must not win
    }
    const fail = (problem) => current && setError(problem.message)

    load()
      .then(() => {
        if (!current) return
        const onProgress = (progress) => {
          if (!current) return
          setLost(false)
          setAnalysis((previous) => ({ ...previous, ...progress }))
          const over = progress.stages.filter(isOver).length
          if (over !== stagesOver || FINISHED.includes(progress.status)) load().catch(fail) // a stage has new results
          stagesOver = over
        }
        stop = followAnalysis(analysisId, onProgress, () => current && setLost(true))
      })
      .catch(fail)
    return () => {
      current = false
      stop()
    }
  }, [analysisId])

  const title = analysis && `${analysis.owner}/${analysis.name}`
  useEffect(() => {
    document.title = title ? `${title} - RepoLens` : 'RepoLens'
    return () => {
      document.title = 'RepoLens'
    }
  }, [title])

  function openCode(place) {
    opener.current = document.activeElement
    setOpen(place)
  }

  function closeCode() {
    setOpen(null)
    opener.current?.focus() // so the keyboard continues where it was
  }

  if (error) {
    return (
      <div className="px-6 py-10">
        <p role="alert" className="text-danger">{error}</p>
        <button type="button" onClick={onRestart} className="mt-4 min-h-11 font-semibold text-primary underline">
          Analyse a repository
        </button>
      </div>
    )
  }
  if (!analysis) return <p className="px-6 py-10 text-secondary-dark">Loading analysis...</p>

  const { stages, status, usage } = analysis
  const stage = (name) => stages.find((item) => item.name === name)
  const stopped = status === 'failed' || status === 'interrupted'
  const running = !FINISHED.includes(status)
  const filesReady = !stopped && stage('map')?.status === 'done'
  const incomplete = stages.filter((item) => item.status === 'failed' || item.status === 'partial')
  const current = stages.filter((item) => item.status === 'running').map((item) => LABELS[item.name] ?? item.name)

  const panel = (key) => ({
    id: `panel-${key}`, role: 'tabpanel', 'aria-labelledby': `tab-${key}`, hidden: tab !== key,
    className: tab === key ? 'flex min-h-0 flex-1 flex-col' : '',
  })
  const shared = { running, open, onOpen: openCode }
  const columns = tab === 'files' ? 'lg:grid-cols-[minmax(260px,340px)_minmax(0,1fr)]' : open ? 'lg:grid-cols-2' : ''
  return (
    <>
      <div className="px-6 pt-4 pb-1">
        <h1 className="text-xl font-semibold break-words">
          {analysis.owner}/<wbr />
          {analysis.name}
        </h1>
        <div className="flex flex-wrap items-center gap-x-6">
          <p className="text-sm text-secondary-dark">
            Commit <span className="font-mono">{analysis.commit_sha.slice(0, 7)}</span>
            {usage?.calls > 0 && `, ${usage.calls} model ${usage.calls === 1 ? 'call' : 'calls'}, ${usage.tokens.toLocaleString('en')} tokens`}
          </p>
          {filesReady && (
            <button type="button" onClick={() => setShowSteps(!showSteps)} aria-expanded={showSteps} aria-controls="steps" className={action}>
              {running ? `Working: ${current.join(', ').toLowerCase() || 'next step'}` : 'Steps'}
              <ChevronDown aria-hidden="true" size={16} className={`shrink-0 transition-transform ${showSteps ? 'rotate-180' : ''}`} />
            </button>
          )}
          {!running && !stopped && (
            <a href={reportUrl(analysisId)} download className={action}>
              <Download aria-hidden="true" size={16} /> Download report
            </a>
          )}
        </div>
        {(showSteps || !filesReady) && (
          <div id="steps" className="mt-2 mb-3">
            <Progress stages={stages} />
          </div>
        )}
        {lost && running && (
          <p role="alert" className="mt-1 mb-2 text-sm text-danger">
            The connection to the RepoLens server was lost. Trying again. If this stays, check that it is running.
          </p>
        )}
        {status === 'queued' && (
          <p role="status" className="mt-3">
            Waiting for another analysis to finish. They run one at a time, because they share the same free quota.
          </p>
        )}
        {status === 'partial' && (
          <p role="status" className="mb-2 text-sm">
            <span className="font-semibold">This result is partial.</span> Not finished:{' '}
            {incomplete.map((item) => (LABELS[item.name] ?? item.name).toLowerCase()).join(', ')}.{' '}
            <button type="button" onClick={() => onRetry(`https://github.com/${title}`)} className="min-h-7 font-semibold text-primary underline">
              Run it again
            </button>
          </p>
        )}
        {stopped && (
          <div role="alert" className="mt-4">
            <p className="font-semibold text-danger">The analysis stopped.</p>
            <p>{analysis.error}</p>
            <button type="button" onClick={onRestart} className="mt-2 min-h-11 font-semibold text-primary underline">
              Try again
            </button>
          </div>
        )}
      </div>

      {filesReady && (
        <>
          {/* Long pages have hundreds of links before the question box. This one shows up only for the keyboard. */}
          <button type="button" onClick={() => document.getElementById('question').focus()} className="sr-only focus:not-sr-only focus:mx-6 focus:self-start focus:py-1.5 focus:text-sm focus:font-semibold focus:text-primary">
            Go to the question box
          </button>
          <Tabs tabs={TABS} selected={tab} onSelect={setTab} />
          <div className={`grid min-h-72 flex-1 grid-rows-[minmax(0,1fr)_auto] ${columns}`}>
            <div className={`flex min-h-0 min-w-0 flex-col ${tab === 'files' || open ? 'border-line lg:border-r' : ''}`}>
              <div {...panel('overview')}>
                <Overview summary={analysis.summary} stage={stage('summary')} {...shared} />
              </div>
              {/* Kept in the page while hidden, so open folders stay open. */}
              <div {...panel('files')}>
                <FileList files={analysis.files} selected={open?.path} onSelect={(path) => openCode({ path, start: null, end: null })} />
              </div>
              <div {...panel('architecture')}>
                {tab === 'architecture' && ( // drawn on the first visit, because Mermaid is a large download
                  <div className="min-h-0 flex-1 overflow-y-auto">
                    <Architecture diagram={analysis.architecture} stage={stage('architecture')} {...shared} />
                  </div>
                )}
              </div>
              <div {...panel('explanation')}>
                <Explanation explanation={analysis.explanation} files={analysis.files} stage={stage('explanation')} {...shared} />
              </div>
              <div {...panel('review')}>
                <Review review={analysis.review} stage={stage('review')} checkStage={stage('verify')} {...shared} />
              </div>
            </div>
            {/* The code uses the full height beside a page. The file list is too narrow for the questions below it. */}
            {(open || tab === 'files') && (
              <div className={`min-h-0 min-w-0 ${open ? 'contents lg:grid' : 'hidden lg:block'} lg:col-start-2 lg:row-start-1 ${tab === 'files' ? '' : 'lg:row-span-2'}`}>
                {open ? (
                  <CodePane analysisId={analysisId} target={open} onClose={closeCode} />
                ) : (
                  <p className="p-6 text-secondary-dark">Choose a file to read it here.</p>
                )}
              </div>
            )}
            <div className={`row-start-2 min-w-0 ${tab === 'files' ? 'lg:col-span-2' : open ? 'lg:border-r lg:border-line' : ''}`}>
              <QuestionBar analysisId={analysisId} ready={stage('index')?.status === 'done'} open={open} onOpen={openCode} />
            </div>
          </div>
        </>
      )}
    </>
  )
}
