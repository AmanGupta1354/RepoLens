// The pages and what they share: the background and the link that skips the header.
import { Route, Routes, useLocation } from 'react-router'
import CometBackground from './background/CometBackground.jsx'
import SilkBackground from './background/SilkBackground.jsx'
import Account from './pages/Account.jsx'
import Analyzing from './pages/Analyzing.jsx'
import Landing from './pages/Landing.jsx'
import NotFound from './pages/NotFound.jsx'
import Report from './pages/Report.jsx'
import Sample from './pages/Sample.jsx'
import SignIn from './pages/SignIn.jsx'
import { AccountProvider, NeedsAccount } from './useAccount.jsx'

export default function App() {
  const { pathname } = useLocation()
  const isFull = ['/report', '/sample', '/account'].some((start) => pathname.startsWith(start)) // text everywhere
  return (
    <AccountProvider>
      <a href="#main" className="skip">
        Skip to the content
      </a>
      <div className={isFull ? 'background background-quiet' : 'background'} aria-hidden="true">
        <SilkBackground />
        <CometBackground quiet={isFull} />
      </div>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/analyzing/:id" element={<NeedsAccount><Analyzing /></NeedsAccount>} />
        <Route path="/report/:id" element={<NeedsAccount><Report /></NeedsAccount>} />
        <Route path="/account" element={<NeedsAccount><Account /></NeedsAccount>} />
        <Route path="/sign-in" element={<SignIn key="sign-in" kind="sign-in" />} />
        <Route path="/sign-up" element={<SignIn key="sign-up" kind="sign-up" />} />
        <Route path="/new-password" element={<SignIn key="new-password" kind="new-password" />} />
        <Route path="/sample" element={<Sample />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AccountProvider>
  )
}
