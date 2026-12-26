import { useEffect, useState } from 'react'
import { FINISHED, followAnalysis, getAnalysis } from '../api.js'
import CodePane from './CodePane.jsx'
import FileList from './FileList.jsx'
import Progress from './Progress.jsx'

export default function Results({ analysisId, onRestart }) {
  const [analysis, setAnalysis] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    let current = true
    let stop = () => {}
    const load = () => getAnalysis(analysisId).then((result) => current && setAnalysis(result))
    const fail = (problem) => current && setError(problem.message)

    load()
      .then(() => {
        if (!current) return
        stop = followAnalysis(analysisId, (progress) => {
          if (!current) return
          setAnalysis((previous) => ({ ...previous, ...progress }))
          if (FINISHED.includes(progress.status)) load().catch(fail) // now the file list is ready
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

  const repo = `${analysis.owner}/${analysis.name}`
  const stopped = analysis.status === 'failed' || analysis.status === 'interrupted'
  const ready = analysis.status === 'complete' || analysis.status === 'partial'
  return (
    <>
      <div className="px-6 pt-6">
        <h1 className="text-xl font-semibold break-all">{repo}</h1>
        <p className="mt-1 mb-2 text-sm text-secondary-dark">
          Commit <span className="font-mono">{analysis.commit_sha.slice(0, 7)}</span>
        </p>
        {ready ? (
          <details>
            <summary className="flex min-h-11 w-fit cursor-pointer items-center text-sm font-semibold text-primary hover:underline">
              Analysis finished. Show steps
            </summary>
            <Progress stages={analysis.stages} />
          </details>
        ) : (
          <Progress stages={analysis.stages} />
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
      {ready && (
        <div className="mt-2 grid min-h-0 flex-1 border-t border-line lg:grid-cols-[minmax(260px,340px)_minmax(0,1fr)]">
          <div className={`min-h-0 border-line lg:flex lg:flex-col lg:border-r ${selected ? 'hidden' : 'flex flex-col'}`}>
            <FileList files={analysis.files} selected={selected} onSelect={setSelected} />
          </div>
          {selected ? (
            <CodePane analysisId={analysisId} path={selected} onClose={() => setSelected(null)} />
          ) : (
            <p className="hidden p-6 text-secondary-dark lg:block">Choose a file to read it here.</p>
          )}
        </div>
      )}
    </>
  )
}
