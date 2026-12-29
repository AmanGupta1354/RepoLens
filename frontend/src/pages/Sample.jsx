// A real report of RepoLens about its own code, saved as files. It works without a server and without keys.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { getSample, getSampleFiles } from '../api.js'
import SiteHeader from '../components/SiteHeader.jsx'
import ReportView from '../report/ReportView.jsx'
import { useTitle } from '../useTitle.js'

const day = (time) => new Date(time).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })

export default function Sample() {
  const [analysis, setAnalysis] = useState(null)
  const [error, setError] = useState(null)
  const files = useRef(null)
  useTitle('Sample report')

  useEffect(() => {
    getSample().then(setAnalysis, (problem) => setError(problem.message))
  }, [])

  // All files are in one large download, so it starts only when somebody opens the first one.
  const loadFile = useCallback(async (path) => {
    files.current ??= getSampleFiles()
    const file = (await files.current)[path]
    if (!file) throw new Error('This file is not part of the sample.')
    return file
  }, [])

  if (!analysis) {
    return (
      <>
        <SiteHeader />
        <main id="main" className="message-page">
          {error ? (
            <>
              <h1>The sample could not be loaded</h1>
              <p role="alert">{error}</p>
            </>
          ) : (
            <p role="status">Loading the sample</p>
          )}
        </main>
      </>
    )
  }
  return (
    <ReportView
      analysis={analysis}
      loadFile={loadFile}
      chat={null}
      notices={<p>Sample report: RepoLens read its own code on {day(analysis.created_at)}. Nothing in it was written by hand.</p>}
      actions={
        <Link to="/" className="link">
          Analyze a repository
        </Link>
      }
    />
  )
}
