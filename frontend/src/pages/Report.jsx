// The report of an analysis on the server. It also works while the analysis is still running.
import { Download } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { getFile, hasReport, isFinished, reportUrl, startAnalysis } from '../api.js'
import SiteHeader from '../components/SiteHeader.jsx'
import ReportView from '../report/ReportView.jsx'
import { useChat } from '../report/useChat.js'
import { stepsOf, unfinished } from '../steps.js'
import { useAnalysis } from '../useAnalysis.js'
import { useTitle } from '../useTitle.js'

function Notices({ analysis, lost, watched }) {
  const navigate = useNavigate()
  const [problem, setProblem] = useState(null)
  const { id, status, error } = analysis

  async function again() {
    try {
      const started = await startAnalysis(`https://github.com/${analysis.owner}/${analysis.name}`)
      navigate(`/analyzing/${started.id}`)
    } catch (reason) {
      setProblem(reason.message)
    }
  }

  if (problem) return <p role="alert">{problem}</p>
  if (!isFinished(status)) {
    if (lost) {
      return (
        <p role="alert">The connection to the RepoLens server was lost. Trying again. If this stays, check that it is running.</p>
      )
    }
    const steps = stepsOf(analysis, 0)
    const current = steps.find((step) => step.status === 'running') ?? steps.find((step) => step.status === 'waiting')
    return (
      <p role="status">
        Still working{current && `: ${current.label.toLowerCase()}`}. New results appear here by themselves.{' '}
        <Link to={`/analyzing/${id}`}>See the progress</Link>
      </p>
    )
  }
  if (!hasReport(status)) {
    return (
      <p role="status">
        {error ?? 'The analysis stopped.'} Only what was ready is shown.{' '}
        <button type="button" className="text-button" onClick={again}>
          Start it again
        </button>
      </p>
    )
  }
  if (status === 'partial') {
    const missing = unfinished(analysis).map((step) => step.label.toLowerCase())
    return (
      <p role="status">
        This result is partial. Not finished: {missing.join(', ')}.{' '}
        <button type="button" className="text-button" onClick={again}>
          Run it again
        </button>
      </p>
    )
  }
  return watched ? <p role="status">The full report is ready.</p> : null
}

export default function Report() {
  const { id = '' } = useParams()
  const { analysis, error, lost } = useAnalysis(id)
  const chat = useChat(id, analysis?.stages.find((stage) => stage.name === 'index')?.status === 'done')
  const loadFile = useCallback((path) => getFile(id, path), [id])
  const [watched, setWatched] = useState(false) // the reader was here before it was finished
  const status = analysis?.status
  useTitle(analysis && `${analysis.owner}/${analysis.name}`)
  useEffect(() => {
    if (status && !isFinished(status)) setWatched(true)
  }, [status])

  if (!analysis) {
    return (
      <>
        <SiteHeader />
        <main id="main" className="message-page">
          {error ? (
            <>
              <h1>This report could not be opened</h1>
              <p role="alert">{error}</p>
              <Link to="/" className="link">
                Analyze a repository
              </Link>
            </>
          ) : (
            <p role="status">Loading the report</p>
          )}
        </main>
      </>
    )
  }
  return (
    <ReportView
      key={id}
      analysis={analysis}
      loadFile={loadFile}
      chat={chat}
      notices={<Notices analysis={analysis} lost={lost} watched={watched} />}
      actions={
        <>
          {hasReport(analysis.status) && (
            <a href={reportUrl(id)} download className="link">
              <Download aria-hidden="true" size={16} /> Download{' '}
              <span className="not-on-phones">report</span>
            </a>
          )}
          <Link to="/" className="link">
            New analysis
          </Link>
        </>
      }
    />
  )
}
