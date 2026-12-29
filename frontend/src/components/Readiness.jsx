// Tells a new user what is not set up yet, before they wait for an analysis. Says nothing if everything is fine.
import { useEffect, useState } from 'react'
import { getHealth } from '../api.js'

const RETRY_MS = 2000

function describe({ providers }) {
  const wanted = providers.filter((provider) => provider.enabled)
  const missing = wanted.filter((provider) => !provider.usable)
  if (missing.length === 0) return null
  const reasons = `${missing.map((provider) => provider.reason).join('. ')}.`
  return missing.length === wanted.length
    ? {
        title: 'No AI model can be used yet.',
        text: `${reasons} Without a key you still get the list of files, the ranking and the reports of the scanners.`,
      }
    : {
        title: 'Some AI models cannot be used.',
        text: `${reasons} The others take over, so a result can take longer or have gaps.`,
      }
}

export default function Readiness() {
  const [problem, setProblem] = useState(null)

  useEffect(() => {
    let current = true
    let timer
    async function check() {
      const next = await getHealth().then(describe, (error) => ({ title: error.message, text: '', retry: true }))
      if (!current) return
      setProblem(next)
      if (next?.retry) timer = setTimeout(check, RETRY_MS) // the page can be ready before the server is
    }
    check()
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [])

  if (!problem) return null
  return (
    <p role="status" className="setup-problem">
      <strong>{problem.title}</strong> {problem.text}
    </p>
  )
}
