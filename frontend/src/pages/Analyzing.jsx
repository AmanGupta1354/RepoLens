import { BookOpenText } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { cancelAnalysis, hasReport, isFinished, startAnalysis } from '../api.js'
import CardDeck from '../components/CardDeck.jsx'
import SiteHeader from '../components/SiteHeader.jsx'
import Steps from '../components/Steps.jsx'
import '../styles/analyzing.css'
import { useAnalysis } from '../useAnalysis.js'
import { useTitle } from '../useTitle.js'

// Asks once more, because minutes of work are lost.
function Cancel({ id, onProblem }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)

  async function cancel() {
    setBusy(true)
    try {
      await cancelAnalysis(id) // the page hears about it through the progress events
    } catch (problem) {
      onProblem(problem.message)
      setBusy(false)
    }
  }

  if (!asking) {
    return (
      <button type="button" className="link" onClick={() => setAsking(true)}>
        Cancel analysis
      </button>
    )
  }
  return (
    <div className="cancel" role="group" aria-label="Cancel this analysis?">
      <p>Cancel this analysis? The work so far cannot be continued.</p>
      <button type="button" className="button" onClick={cancel} disabled={busy} autoFocus>
        {busy ? 'Cancelling' : 'Yes, cancel it'}
      </button>
      <button type="button" className="link" onClick={() => setAsking(false)} disabled={busy}>
        Keep going
      </button>
    </div>
  )
}

function Stopped({ analysis, onProblem }) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)

  async function again() {
    setBusy(true)
    try {
      const { id } = await startAnalysis(`https://github.com/${analysis.owner}/${analysis.name}`)
      navigate(`/analyzing/${id}`)
    } catch (problem) {
      onProblem(problem.message)
    }
    setBusy(false)
  }

  return (
    <div role="alert" className="stopped">
      <p>{analysis.error ?? 'The analysis stopped before it was finished.'}</p>
      <div>
        <button type="button" className="button primary" onClick={again} disabled={busy}>
          {busy ? 'Starting' : 'Start it again'}
        </button>
        <Link to="/" className="link">
          Analyze another repository
        </Link>
      </div>
    </div>
  )
}

const HEADINGS = {
  failed: 'The analysis failed',
  interrupted: 'The analysis was interrupted',
  cancelled: 'The analysis was cancelled',
}

export default function Analyzing() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const { analysis, error, lost } = useAnalysis(id)
  const [problem, setProblem] = useState(null)
  const title = analysis && `${analysis.owner}/${analysis.name}`
  const status = analysis?.status
  useTitle(title && (HEADINGS[status] ?? `Analyzing ${title}`))

  useEffect(() => setProblem(null), [id])
  useEffect(() => {
    if (status && hasReport(status)) navigate(`/report/${id}`, { replace: true })
  }, [status, id, navigate])

  if (error) {
    return (
      <>
        <SiteHeader />
        <main id="main" className="message-page">
          <h1>This analysis could not be opened</h1>
          <p role="alert">{error}</p>
          <Link to="/" className="link">
            Analyze a repository
          </Link>
        </main>
      </>
    )
  }

  const running = status !== undefined && !isFinished(status)
  const ready = analysis?.summary ? 'summary' : analysis?.explanation && 'explanation'
  return (
    <>
      <SiteHeader />
      <main id="main" className="analyzing">
        <div className="analyzing-main">
          <h1>{HEADINGS[status] ?? 'Going through your files'}</h1>
          <p className="repo-line breakable">
            {analysis ? (
              <>
                {title} <span className="muted">at commit {analysis.commit_sha.slice(0, 7)}</span>
              </>
            ) : (
              <span className="muted">Loading</span>
            )}
          </p>
          {status === 'queued' && (
            <p role="status" className="notice">
              Waiting for another analysis to finish. They run one at a time, because they share the same free quota.
            </p>
          )}
          {lost && running && (
            <p role="alert" className="notice">
              The connection to the RepoLens server was lost. Trying again. If this stays, check that it is running.
            </p>
          )}
          {analysis && !running && !hasReport(analysis.status) && <Stopped analysis={analysis} onProblem={setProblem} />}
          {problem && (
            <p role="alert" className="notice problem">
              {problem}
            </p>
          )}
          {(!analysis || running) && <CardDeck key={id} analysisId={id} files={analysis?.files ?? []} />}
        </div>

        {analysis && (
          <aside className="progress" aria-label="Progress">
            <Steps progress={analysis} />
            <div className="progress-actions">
              <button type="button" className="button" disabled={!ready} onClick={() => navigate(`/report/${id}?tab=${ready}`)}>
                <BookOpenText aria-hidden="true" size={18} /> Read the {ready ?? 'explanation'}
              </button>
              {running && <Cancel id={id} onProblem={setProblem} />}
            </div>
            {running && (
              <p className="muted small">
                {ready
                  ? `The ${ready} is ready. The report opens by itself when everything is done.`
                  : 'The explanation comes first, then the summary. The report opens by itself when everything is done.'}
              </p>
            )}
          </aside>
        )}
      </main>
    </>
  )
}
