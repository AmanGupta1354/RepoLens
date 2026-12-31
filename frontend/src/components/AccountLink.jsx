import { CircleUserRound } from 'lucide-react'
import { Link, useLocation } from 'react-router'
import { useAccount } from '../useAccount.jsx'

const FORMS = ['/sign-in', '/sign-up', '/new-password'] // these already know where the reader came from

// Shows nothing until it is known whether someone is signed in, so that the words do not jump.
export default function AccountLink({ className }) {
  const { account } = useAccount()
  const { pathname, search, state } = useLocation()
  if (account === undefined) return null
  if (account === null) {
    return (
      <Link to="/sign-in" state={FORMS.includes(pathname) ? state : { from: pathname + search }} className={className}>
        Sign in
      </Link>
    )
  }
  return (
    <Link to="/account" className={className} title={account.email}>
      <CircleUserRound aria-hidden="true" size={18} />
      <span>Account</span>
    </Link>
  )
}
