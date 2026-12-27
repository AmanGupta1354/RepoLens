import { useEffect, useState } from 'react'
import { FINISHED, followAnalysis, getAnalysis } from '../api.js'
import Architecture from './Architecture.jsx'
import Chat from './Chat.jsx'
import CodePane from './CodePane.jsx'
import FileList from './FileList.jsx'
import Overview from './Overview.jsx'
import Progress, { LABELS } from './Progress.jsx'
import Review from './Review.jsx'
import Tabs from './Tabs.jsx'

const TABS = [
  ['overview', 'Overview'],
  ['files', 'Files'],
  ['architecture', 'Architecture'],
  ['review', 'Review'],
  ['chat', 'Chat'],
]
const isOver = (stage) => stage.status !== 'waiting' && stage.status !== 'running'

export default function Results({ analysisId, onRestart, onRetry }) {
  const [analysis, setAnalysis] = useState(null)
  const [error, setError] = useState(null)
  const [tab, setTab] = useState('overview')
  const [open, setOpen] = useState(null) // the code on show: { path, start, end }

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
        stop = followAnalysis(analysisId, (progress) => {
          if (!current) return
          setAnalysis((previous) => ({ ...previous, ...progress }))
          const over = progress.stages.filter(isOver).length
          if (over !== stagesOver || FINISHED.includes(progress.status)) load().catch(fail) // a stage has new results
          stagesOver = over
        })
      })
      .catch(fail)
    return () => {
      current = false
      stop()
    }
  }, [analysisId])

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
  const chatReady = stage('index')?.status === 'done'
  const incomplete = stages.filter((item) => item.status === 'failed' || item.status === 'partial')
  const current = stages.filter((item) => item.status === 'running').map((item) => LABELS[item.name] ?? item.name)

  const panel = (key) => ({ id: `panel-${key}`, role: 'tabpanel', 'aria-labelledby': `tab-${key}`, hidden: tab !== key })
  const columns = tab === 'files' ? 'lg:grid-cols-[minmax(260px,340px)_minmax(0,1fr)]' : open ? 'lg:grid-cols-2' : ''
  return (
    <>
      <div className="px-6 pt-5 pb-2">
        <h1 className="text-xl font-semibold break-all">{`${analysis.owner}/${analysis.name}`}</h1>
        <p className="mt-1 text-sm text-secondary-dark">
          Commit <span className="font-mono">{analysis.commit_sha.slice(0, 7)}</span>
          {usage?.calls > 0 && `, ${usage.calls} model calls, ${usage.tokens.toLocaleString('en')} tokens`}
        </p>
        {filesReady ? (
          <details>
            <summary className="flex min-h-11 w-fit cursor-pointer items-center text-sm font-semibold text-primary hover:underline">
              {running ? `Working: ${current.join(', ').toLowerCase() || 'next step'}` : status === 'partial' ? 'Finished with gaps' : 'Finished'}
              . Show steps
            </summary>
            <Progress stages={stages} />
          </details>
        ) : (
          <div className="mt-3">
            <Progress stages={stages} />
          </div>
        )}
        {status === 'queued' && (
          <p role="status" className="mt-3">
            Waiting for another analysis to finish. They run one at a time, because they share the same free quota.
          </p>
        )}
        {status === 'partial' && (
          <div role="status" className="mt-1 text-sm">
            <p>
              <span className="font-semibold">This result is partial.</span> Not finished:{' '}
              {incomplete.map((item) => (LABELS[item.name] ?? item.name).toLowerCase()).join(', ')}.{' '}
              <button type="button" onClick={() => onRetry(`https://github.com/${analysis.owner}/${analysis.name}`)} className="min-h-7 font-semibold text-primary underline">
                Run it again
              </button>
            </p>
          </div>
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
          <Tabs tabs={TABS} selected={tab} onSelect={setTab} />
          <div className={`grid min-h-96 flex-1 grid-rows-[minmax(0,1fr)] lg:min-h-80 ${columns}`}>
            <div className={`flex min-h-0 min-w-0 flex-col ${tab === 'files' || open ? 'border-line lg:border-r' : ''}`}>
              <div {...panel('overview')} className="min-h-0 flex-1 overflow-y-auto">
                <Overview summary={analysis.summary} stage={stage('summary')} running={running} open={open} onOpen={setOpen} />
              </div>
              {/* Kept in the page while hidden, so an answer still arrives and open folders stay open. */}
              <div {...panel('files')} className={tab === 'files' ? 'flex min-h-0 flex-1 flex-col' : ''}>
                <FileList files={analysis.files} selected={open?.path} onSelect={(path) => setOpen({ path, start: null, end: null })} />
              </div>
              <div {...panel('architecture')} className="min-h-0 flex-1 overflow-y-auto">
                {tab === 'architecture' && ( // drawn on the first visit, because Mermaid is a large download
                  <Architecture diagram={analysis.architecture} stage={stage('architecture')} running={running} open={open} onOpen={setOpen} />
                )}
              </div>
              <div {...panel('review')} className="min-h-0 flex-1 overflow-y-auto">
                <Review
                  review={analysis.review}
                  stage={stage('review')}
                  checkStage={stage('verify')}
                  running={running}
                  open={open}
                  onOpen={setOpen}
                />
              </div>
              <div {...panel('chat')} className={tab === 'chat' ? 'flex min-h-0 flex-1 flex-col' : ''}>
                {chatReady ? (
                  <Chat analysisId={analysisId} open={open} onOpen={setOpen} />
                ) : (
                  <p className="p-6 text-secondary-dark">Chat opens when the code is searchable.</p>
                )}
              </div>
            </div>
            {open ? (
              <CodePane analysisId={analysisId} target={open} onClose={() => setOpen(null)} />
            ) : (
              tab === 'files' && <p className="hidden p-6 text-secondary-dark lg:block">Choose a file to read it here.</p>
            )}
          </div>
        </>
      )}
    </>
  )
}
