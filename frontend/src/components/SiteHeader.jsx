import { Link } from 'react-router'
import Logo from './Logo.jsx'
import ThemeSwitch from './ThemeSwitch.jsx'

export const GITHUB = 'https://github.com/AmanGupta1354/RepoLens'

export default function SiteHeader() {
  return (
    <header className="site-header">
      <Logo />
      <nav aria-label="Main">
        <ul>
          <li>
            <Link to="/sample">Sample report</Link>
          </li>
          <li>
            <Link to="/#how-it-works">How it works</Link>
          </li>
          <li>
            <a href={GITHUB}>GitHub</a>
          </li>
        </ul>
      </nav>
      <ThemeSwitch />
    </header>
  )
}
