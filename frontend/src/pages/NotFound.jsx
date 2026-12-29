import { Link } from 'react-router'
import SiteHeader from '../components/SiteHeader.jsx'
import { useTitle } from '../useTitle.js'

export default function NotFound() {
  useTitle('Page not found')
  return (
    <>
      <SiteHeader />
      <main id="main" className="message-page">
        <h1>There is no page here.</h1>
        <p>
          The address may be mistyped. <Link to="/">Go to the start page</Link> to analyze a repository.
        </p>
      </main>
    </>
  )
}
