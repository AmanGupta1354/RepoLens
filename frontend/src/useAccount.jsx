// Who is signed in. All pages share it: undefined means not known yet, null means nobody.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { Navigate, useLocation } from 'react-router'
import { getAccount, onSignedOut } from './api.js'

const AccountContext = createContext({ account: undefined, setAccount: () => {}, refresh: () => {} })

export const useAccount = () => useContext(AccountContext)

export function AccountProvider({ children }) {
  const [account, setAccount] = useState(undefined)

  // Without a server the account stays unknown. The pages then say themselves that they cannot reach it.
  const refresh = useCallback(() => getAccount().then(setAccount, () => {}), [])

  useEffect(() => {
    refresh()
    return onSignedOut(() => setAccount(null)) // the session has ended, for example on another device
  }, [refresh])

  const value = useMemo(() => ({ account, setAccount, refresh }), [account, refresh])
  return <AccountContext value={value}>{children}</AccountContext>
}

// Sends people without an account to the sign-in page, which brings them back here afterwards.
export function NeedsAccount({ children }) {
  const { account } = useAccount()
  const { pathname, search } = useLocation()
  if (account === null) return <Navigate to="/sign-in" state={{ from: pathname + search }} replace />
  return children
}
