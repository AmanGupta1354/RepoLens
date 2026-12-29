// The pages and what they share: the background and the link that skips the header.
import { Route, Routes, useLocation } from 'react-router'
import CometBackground from './background/CometBackground.jsx'
import SilkBackground from './background/SilkBackground.jsx'
import Analyzing from './pages/Analyzing.jsx'
import Landing from './pages/Landing.jsx'
import NotFound from './pages/NotFound.jsx'
import Report from './pages/Report.jsx'
import Sample from './pages/Sample.jsx'

export default function App() {
  const { pathname } = useLocation()
  const isReport = pathname.startsWith('/report') || pathname.startsWith('/sample')
  return (
    <>
      <a href="#main" className="skip">
        Skip to the content
      </a>
      <div className={isReport ? 'background background-quiet' : 'background'} aria-hidden="true">
        <SilkBackground />
        <CometBackground quiet={isReport} />
      </div>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/analyzing/:id" element={<Analyzing />} />
        <Route path="/report/:id" element={<Report />} />
        <Route path="/sample" element={<Sample />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </>
  )
}
