// What the account has used today, its reports, and the way out.
import { LogOut } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { getMyReports, hasReport, signOut } from '../api.js'
import SiteHeader from '../components/SiteHeader.jsx'
import '../styles/account.css'
import { useAccount } from '../useAccount.jsx'
import { useTitle } from '../useTitle.js'

const FIRST = 10 // reports before "Show all"
const STATUS = {
  queued: 'Waiting', running: 'In progress', complete: 'Complete', partial: 'Partial',
  failed: 'Failed', interrupted: 'Interrupted', cancelled: 'Cancelled',
}

const day = (time) => new Date(time).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
const clock = (time) => new Date(time).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })

function Usage({ name, used, limit }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>
        <span className="usage-bar" aria-hidden="true">
          <span style={{ width: `${limit ? Math.min(100, (used / limit) * 100) : 100}%` }} />
        </span>
        {used} of {limit} used
      </dd>
    </div>
  )
}

function Reports({ reports }) {
  const [all, setAll] = useState(false)
  if (reports.length === 0) {
    return (
      <p className="muted">
        You have no reports yet. <Link to="/">Analyze a repository</Link> or look at the <Link to="/sample">sample report</Link>.
      </p>
    )
  }
  return (
    <>
      <ul className="my-reports">
        {(all ? reports : reports.slice(0, FIRST)).map(({ id, owner, name, commit_sha: commit, status, created_at: created }) => (
          <li key={id}>
            <Link to={hasReport(status) ? `/report/${id}` : `/analyzing/${id}`} className="breakable">
              {owner}/{name}
            </Link>
            <span className="muted">Commit {commit.slice(0, 7)}</span>
            <span className="muted">{day(created)}</span>
            <span className={status === 'complete' ? 'muted' : undefined}>{STATUS[status]}</span>
          </li>
        ))}
      </ul>
      {reports.length > FIRST && !all && (
        <button type="button" className="link" onClick={() => setAll(true)}>
          Show all {reports.length} reports
        </button>
      )}
    </>
  )
}

export default function Account() {
  const { account, setAccount, refresh } = useAccount()
  const navigate = useNavigate()
  const [reports, setReports] = useState(null)
  const [problem, setProblem] = useState(null)
  const left = useRef(false)
  useTitle('Your account')

  useEffect(() => {
    refresh() // the numbers may be from an earlier page
    getMyReports().then(setReports, (reason) => setProblem(reason.message))
  }, [refresh])

  // Only when this page is gone: before that, a missing account would lead to the sign-in page.
  useEffect(() => () => {
    if (left.current) setAccount(null)
  }, [setAccount])

  async function leave() {
    setProblem(null)
    try {
      await signOut()
    } catch (reason) {
      return setProblem(reason.message) // still signed in, so do not pretend otherwise
    }
    left.current = true
    navigate('/')
  }

  return (
    <>
      <SiteHeader />
      <main id="main" className="account-page account-wide">
        <div className="account-top">
          <div>
            <h1>Your account</h1>
            <p className="muted breakable">{account?.email}</p>
          </div>
          <button type="button" className="button" onClick={leave}>
            <LogOut aria-hidden="true" size={18} /> Sign out
          </button>
        </div>
        {problem && (
          <p role="alert" className="problem">
            {problem}
          </p>
        )}
        {account && (
          <section aria-labelledby="usage-title">
            <h2 id="usage-title">Today</h2>
            <dl className="usage">
              <Usage name="New analyses" {...account.analyses} />
              <Usage name="Questions" {...account.questions} />
            </dl>
            <p className="muted small">
              Everybody shares the same free AI models, so each account has a daily limit. It starts again at {clock(account.resets_at)}.
              Opening a report that already exists is free.
            </p>
          </section>
        )}
        <section aria-labelledby="reports-title">
          <h2 id="reports-title">Your reports</h2>
          {reports ? <Reports reports={reports} /> : !problem && <p role="status">Loading your reports</p>}
        </section>
      </main>
    </>
  )
}
