// Three lines of code, and a comet that goes along the middle one. The same drawing is in public/favicon.svg,
// which always has the colours of the dark theme.
import { Link } from 'react-router'

export default function Logo() {
  return (
    <Link to="/" className="logo">
      <svg aria-hidden="true" viewBox="0 0 28 24" width="28" height="24">
        <path d="M3 4.5h15M3 19.5h11" stroke="var(--edge)" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M2 12 21 8.6a3.45 3.45 0 0 1 0 6.8Z" fill="var(--accent)" />
        <circle cx="21.6" cy="12" r="3.6" fill="var(--text)" />
      </svg>
      RepoLens
    </Link>
  )
}
