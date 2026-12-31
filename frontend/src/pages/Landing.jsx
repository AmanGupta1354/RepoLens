import { BookOpenText, MessageSquareText, SearchCheck, Workflow } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { startAnalysis } from '../api.js'
import Layers from '../components/Layers.jsx'
import Readiness from '../components/Readiness.jsx'
import SiteHeader, { GITHUB } from '../components/SiteHeader.jsx'
import UrlForm from '../components/UrlForm.jsx'
import '../styles/landing.css'
import { useAccount } from '../useAccount.jsx'
import { useTitle } from '../useTitle.js'

function describeLimit(account) {
  if (account === undefined) return null
  if (account === null) return 'You need an account to start one.'
  const { used, limit } = account.analyses
  return `You have ${Math.max(0, limit - used)} of ${limit} new analyses left today.`
}

const OFFERS = [
  [BookOpenText, 'What, why and how', 'What the project does, which problem it solves and how it works, in chapters.'],
  [Workflow, 'Architecture map', 'The main parts. Every arrow is an import, a call or a request in the code.'],
  [SearchCheck, 'Verified review', 'A second AI model tries to disprove each finding. You see its reasons.'],
  [MessageSquareText, 'Ask the repo', 'Answers that link to the exact files and lines they come from.'],
]

const STEPS = [
  [
    'It reads the code and never runs it',
    'Files come straight from Git. Keys and passwords are hidden before anything is saved or sent to an AI model.',
  ],
  [
    'It connects the files',
    'Imports, calls and HTTP requests become a graph. It decides which files matter most and which arrows the map may show.',
  ],
  [
    'It writes with sources',
    'AI models write the summary and the explanation. A paragraph that does not match the code it was given is dropped.',
  ],
  [
    'It checks its own findings',
    'A finding must quote the exact lines. Then another model, which cannot see the first one’s reasons, tries to prove it wrong.',
  ],
  ['You ask the rest', 'The chat searches the code for each question and shows the lines behind the answer.'],
]

export default function Landing() {
  const navigate = useNavigate()
  const { hash, search, state } = useLocation()
  const { account } = useAccount()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  useTitle(null)

  useEffect(() => {
    if (hash === '#how-it-works') document.getElementById('how-it-works')?.scrollIntoView?.()
  }, [hash])

  // Older links to an analysis look like /?analysis=...
  const old = new URLSearchParams(search).get('analysis')
  if (old) return <Navigate to={`/report/${encodeURIComponent(old)}`} replace />

  // The address comes back with the reader, so nobody has to type it twice.
  const signInFirst = (url) => navigate('/sign-in', { state: { from: '/', url } })

  async function analyze(url) {
    if (account === null) return signInFirst(url)
    setBusy(true)
    setError(null)
    try {
      const { id } = await startAnalysis(url)
      navigate(`/analyzing/${id}`)
    } catch (problem) {
      if (problem.status === 401) return signInFirst(url)
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <>
      <SiteHeader />
      <main id="main">
        <div className="hero">
          <div>
            <h1>See what your code is hiding.</h1>
            <p className="hero-line">
              RepoLens reads a public GitHub repository and explains what it does and how, with an architecture map, a code review and a
              link to the lines behind every statement.
            </p>
            <UrlForm onSubmit={analyze} busy={busy} error={error} note={describeLimit(account)} first={state?.url} />
            <Readiness />
          </div>
          <Layers />
        </div>

        <ul className="offers">
          {OFFERS.map(([Icon, title, text]) => (
            <li key={title}>
              <Icon aria-hidden="true" size={20} />
              <div>
                <h2 className="offer-title">{title}</h2>
                <p>{text}</p>
              </div>
            </li>
          ))}
        </ul>

        <section id="how-it-works" className="how" aria-labelledby="how-title">
          <div className="how-intro">
            <h2 id="how-title">How it works</h2>
            <p>
              Nothing is executed, so no finding is proven. RepoLens misses bugs, and some of its findings are wrong. The{' '}
              <a href={`${GITHUB}/blob/main/eval/RESULTS.md`}>measured results</a> show how often.
            </p>
          </div>
          <ol className="how-steps">
            {STEPS.map(([title, text]) => (
              <li key={title}>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>
      <footer className="site-footer">
        <p>RepoLens runs on your own computer, with free AI models.</p>
        <a href={GITHUB}>Source code on GitHub</a>
      </footer>
    </>
  )
}
