// Three forms that look alike: sign in, create an account, and set a new password with the recovery code.
import { LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { newPassword, signIn, signUp } from '../api.js'
import PasswordField from '../components/PasswordField.jsx'
import RecoveryCode from '../components/RecoveryCode.jsx'
import SiteHeader from '../components/SiteHeader.jsx'
import '../styles/account.css'
import { useAccount } from '../useAccount.jsx'
import { useTitle } from '../useTitle.js'

const MIN_PASSWORD = 8 // the backend checks it again

const FORMS = {
  'sign-in': {
    title: 'Welcome back.',
    text: 'Sign in to analyze a repository and to open your reports.',
    fields: ['email', 'password'],
    action: 'Sign in',
    busy: 'Signing in',
    send: signIn,
  },
  'sign-up': {
    title: 'Create your account.',
    text: 'It keeps your reports and your questions together. RepoLens sends no emails.',
    fields: ['email', 'password'],
    action: 'Create account',
    busy: 'Creating',
    send: signUp,
  },
  'new-password': {
    title: 'Set a new password.',
    text: 'Use the recovery code that you saved when you created the account.',
    fields: ['email', 'code', 'password'],
    action: 'Set the new password',
    busy: 'Saving',
    send: newPassword,
  },
}

// What is wrong with a field, or nothing.
const CHECKS = {
  email: (value) => !/^\S+@\S+\.\S+$/.test(value.trim()) && 'Enter an email address like name@example.com.',
  code: (value) => value.replace(/[^a-z0-9]/gi, '').length !== 16 && 'The recovery code has 16 letters and numbers.',
  password: (value, isNew) =>
    isNew ? value.length < MIN_PASSWORD && `Use at least ${MIN_PASSWORD} characters.` : !value && 'Enter your password.',
}

export default function SignIn({ kind }) {
  const { title, text, fields, action, busy: busyText, send } = FORMS[kind]
  const { account, setAccount } = useAccount()
  const { state } = useLocation()
  const navigate = useNavigate()
  const [values, setValues] = useState({ email: '', code: '', password: '' })
  const [problems, setProblems] = useState({})
  const [failure, setFailure] = useState(null)
  const [busy, setBusy] = useState(false)
  const [code, setCode] = useState(null) // the new recovery code, which is shown once
  useTitle(action)

  const isNew = kind !== 'sign-in'
  const goBack = () => navigate(state?.from ?? '/', { replace: true, state: { url: state?.url } })

  if (code) return <RecoveryCode code={code} onDone={goBack} />
  if (account && !busy) return <Navigate to={state?.from ?? '/'} state={{ url: state?.url }} replace />

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const found = Object.fromEntries(fields.map((name) => [name, CHECKS[name](values[name], isNew)]).filter(([, problem]) => problem))
    setProblems(found)
    setFailure(null)
    const first = fields.find((name) => found[name])
    if (first) return document.getElementById(first).focus()
    setBusy(true)
    try {
      const { recovery_code: made, ...signedIn } = await send(values)
      if (made) setCode(made) // before the account, because a signed-in reader is sent on
      setAccount(signedIn)
    } catch (problem) {
      setFailure(problem.message)
    }
    setBusy(false)
  }

  const field = (name) => ({
    id: name,
    name,
    value: values[name],
    onChange: (event) => {
      setValues({ ...values, [name]: event.target.value })
      setProblems({ ...problems, [name]: undefined })
    },
    'aria-invalid': Boolean(problems[name]),
    'aria-describedby': problems[name] ? `${name}-problem` : name === 'password' && isNew ? 'password-hint' : undefined,
  })
  const problem = (name) =>
    problems[name] && (
      <p id={`${name}-problem`} className="problem small">
        {problems[name]}
      </p>
    )

  return (
    <>
      <SiteHeader />
      <main id="main" className="account-page">
        <h1>{title}</h1>
        <p className="muted">{text}</p>
        <form className="account-form" onSubmit={submit} noValidate>
          <div>
            <label htmlFor="email">Email address</label>
            <input type="email" autoComplete="username" autoCapitalize="none" spellCheck={false} {...field('email')} />
            {problem('email')}
          </div>
          {fields.includes('code') && (
            <div>
              <label htmlFor="code">Recovery code</label>
              <input type="text" className="code-input" autoComplete="off" spellCheck={false} {...field('code')} />
              {problem('code')}
            </div>
          )}
          <div>
            <div className="account-label">
              <label htmlFor="password">{kind === 'new-password' ? 'New password' : 'Password'}</label>
              {kind === 'sign-in' && (
                <Link to="/new-password" state={state}>
                  Forgot your password?
                </Link>
              )}
            </div>
            <PasswordField autoComplete={isNew ? 'new-password' : 'current-password'} {...field('password')} />
            {problem('password') ||
              (isNew && (
                <p id="password-hint" className="muted small">
                  At least {MIN_PASSWORD} characters.
                </p>
              ))}
          </div>
          {failure && (
            <p role="alert" className="problem">
              {failure}
            </p>
          )}
          <button type="submit" className="button primary" disabled={busy}>
            {busy ? busyText : action}
            {busy && <LoaderCircle aria-hidden="true" size={18} className="turning" />}
          </button>
        </form>
        <p className="account-other">
          {kind === 'sign-in' ? 'New here? ' : 'Do you have an account? '}
          <Link to={kind === 'sign-in' ? '/sign-up' : '/sign-in'} state={state}>
            {kind === 'sign-in' ? 'Create an account' : 'Sign in'}
          </Link>
        </p>
      </main>
    </>
  )
}
