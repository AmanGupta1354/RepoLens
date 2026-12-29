// Loads one analysis and keeps it up to date while it runs. The analyzing page and the report both use it.
import { useEffect, useState } from 'react'
import { followAnalysis, getAnalysis, isFinished } from './api.js'

const isOver = (stage) => stage.status !== 'waiting' && stage.status !== 'running'

export function useAnalysis(id) {
  const [analysis, setAnalysis] = useState(null)
  const [error, setError] = useState(null)
  const [lost, setLost] = useState(false) // no connection to the server

  useEffect(() => {
    let current = true
    let stop = () => {}
    let newest = 0
    let stagesOver = -1

    async function load() {
      const turn = ++newest
      const result = await getAnalysis(id)
      if (current && turn === newest) setAnalysis(result) // an older, slower answer must not win
    }
    const fail = (problem) => current && setError(problem.message)

    function onProgress(progress) {
      if (!current) return
      setLost(false)
      setAnalysis((previous) => previous && { ...previous, ...progress })
      const over = progress.stages.filter(isOver).length
      if (over !== stagesOver || isFinished(progress.status)) load().catch(fail) // a stage has new results
      stagesOver = over
    }

    setAnalysis(null)
    setError(null)
    setLost(false)
    load()
      .then(() => {
        if (current) stop = followAnalysis(id, onProgress, () => current && setLost(true))
      })
      .catch(fail)
    return () => {
      current = false
      stop()
    }
  }, [id])

  return { analysis, error, lost }
}
