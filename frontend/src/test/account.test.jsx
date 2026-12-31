import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import { account, button, click, complete, open, openReport, startServer, waiting } from './fakes.jsx'

const CODE = 'K7QM-2XPA-9RTE-WH4C'
const nobody = { '/api/account': [200, null] }
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
const heading = (name) => screen.findByRole('heading', { level: 1, name })
const report = (id, extra = {}) => ({
  id, owner: 'someone', name: `project-${id}`, commit_sha: 'b'.repeat(40), status: 'complete', created_at: '2026-01-02T10:00:00+00:00', ...extra,
})

function start(address, answers = nobody) {
  const server = startServer(answers)
  open(address)
  return server
}

// --- sign in, sign up and out ---

test('signing in brings the reader back to the report they wanted', async () => {
  const server = start('/report/abc?tab=files', { ...nobody, '/api/analyses/abc': [401, { detail: 'Sign in to continue.' }] })
  await heading('Welcome back.')
  expect(window.location.pathname).toBe('/sign-in')
  server.answers['POST /api/account/sign-in'] = [200, account]
  server.answers['/api/analyses/abc'] = [200, complete]
  fireEvent.click(screen.getByRole('link', { name: 'Create an account' })) // looking around does not lose the way
  await heading('Create your account.')
  fireEvent.click(screen.getAllByRole('link', { name: 'Sign in' })[0])
  await heading('Welcome back.')
  type('Email address', 'reader@example.com')
  type('Password', 'a good password')
  click('Sign in')
  expect(await screen.findByRole('tab', { name: /^Files/, selected: true })).toBeTruthy()
  expect(window.location.pathname + window.location.search).toBe('/report/abc?tab=files')
  expect(server.posted()).toEqual([['/api/account/sign-in', { email: 'reader@example.com', password: 'a good password' }]])
})

test('a typed repository address is still there after signing in', async () => {
  const server = start('/')
  await screen.findByText(/You need an account to start one\./)
  type('GitHub repository address', 'https://github.com/a/b')
  click('Analyze repository')
  await heading('Welcome back.')
  expect(server.posted()).toEqual([]) // nothing was started
  server.answers['POST /api/account/sign-in'] = [200, account]
  type('Email address', 'reader@example.com')
  type('Password', 'a good password')
  click('Sign in')
  expect((await screen.findByLabelText('GitHub repository address')).value).toBe('https://github.com/a/b')
  expect(screen.getByText(/You have 2 of 3 new analyses left today\./)).toBeTruthy()
})

test('mistakes are shown at their field before the server is asked', async () => {
  const server = start('/sign-up')
  await heading('Create your account.')
  click('Create account')
  const email = screen.getByLabelText('Email address')
  expect(document.activeElement).toBe(email)
  expect(email.getAttribute('aria-invalid')).toBe('true')
  expect(document.getElementById(email.getAttribute('aria-describedby')).textContent).toContain('name@example.com')
  expect(document.getElementById('password-problem').textContent).toBe('Use at least 8 characters.')
  expect(await problems()).toEqual([])
  type('Email address', 'reader@example.com')
  expect(email.getAttribute('aria-invalid')).toBe('false')
  expect(server.posted()).toEqual([])
})

test('the server explains why it refused, and what was typed stays', async () => {
  const server = start('/sign-in')
  await heading('Welcome back.')
  server.answers['POST /api/account/sign-in'] = [422, { detail: 'The email address or the password is wrong.' }]
  type('Email address', 'reader@example.com')
  type('Password', 'wrong')
  click('Sign in')
  expect((await screen.findByRole('alert')).textContent).toBe('The email address or the password is wrong.')
  expect(screen.getByLabelText('Email address').value).toBe('reader@example.com')
  expect(button('Sign in').disabled).toBe(false)
})

test('a password can be looked at', async () => {
  start('/sign-in')
  await heading('Welcome back.')
  const password = screen.getByLabelText('Password')
  expect([password.type, password.autocomplete]).toEqual(['password', 'current-password'])
  click('Show the password')
  expect(password.type).toBe('text')
  click('Hide the password')
  expect(password.type).toBe('password')
})

test('a new account shows its recovery code once and only then goes on', async () => {
  const server = start('/sign-up')
  await heading('Create your account.')
  server.answers['POST /api/account'] = [201, { ...account, recovery_code: CODE }]
  type('Email address', 'reader@example.com')
  type('Password', 'a good password')
  click('Create account')
  const title = await heading('Save your recovery code.')
  await waitFor(() => expect(document.activeElement).toBe(title))
  expect(screen.getByText(CODE)).toBeTruthy()
  expect(await problems()).toEqual([])
  const writeText = vi.fn(async () => {})
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
  click('Copy the code')
  expect(await screen.findByText('Copied.')).toBeTruthy()
  expect(writeText).toHaveBeenCalledWith(CODE)
  click('I saved it')
  await heading('See what your code is hiding.')
  expect(screen.queryByText(CODE)).toBeNull()
})

test('a forgotten password is replaced with the recovery code', async () => {
  const server = start('/sign-in')
  await heading('Welcome back.')
  fireEvent.click(screen.getByRole('link', { name: 'Forgot your password?' }))
  await heading('Set a new password.')
  expect(await problems()).toEqual([])
  type('Email address', 'reader@example.com')
  type('Recovery code', 'K7QM')
  type('New password', 'a new password')
  click('Set the new password')
  expect(screen.getByText('The recovery code has 16 letters and numbers.')).toBeTruthy()
  server.answers['POST /api/account/new-password'] = [200, { ...account, recovery_code: 'AAAA-BBBB-CCCC-DDDD' }]
  type('Recovery code', CODE.toLowerCase())
  click('Set the new password')
  expect(await screen.findByText('AAAA-BBBB-CCCC-DDDD')).toBeTruthy() // the old code is used up
  expect(server.posted().at(-1)[1]).toEqual({ email: 'reader@example.com', recovery_code: CODE.toLowerCase(), password: 'a new password' })
})

test('someone who is signed in does not see the sign-in page', async () => {
  start('/sign-in', {})
  await heading('See what your code is hiding.')
  expect(screen.getByRole('link', { name: 'Account' })).toBeTruthy()
})

// --- the account page ---

test('the account page shows the use of today and the reports', async () => {
  const many = Array.from({ length: 12 }, (_, i) => report(`r${i}`))
  start('/account', { '/api/account/reports': [200, [report('new', { status: 'running' }), report('bad', { status: 'failed' }), ...many]] })
  expect(await screen.findByText('1 of 3 used')).toBeTruthy()
  expect(screen.getByText('2 of 30 used')).toBeTruthy()
  const reports = within(await screen.findByRole('region', { name: 'Your reports' }))
  await waitFor(() => expect(reports.getAllByRole('listitem')).toHaveLength(10))
  expect(reports.getAllByRole('link').slice(0, 3).map((link) => link.getAttribute('href'))).toEqual(['/analyzing/new', '/analyzing/bad', '/report/r0'])
  expect(await problems()).toEqual([])
  click('Show all 14 reports')
  expect(reports.getAllByRole('listitem')).toHaveLength(14)
})

test('an account without reports says what to do', async () => {
  start('/account', { '/api/account/reports': [200, []] })
  expect(await screen.findByText(/You have no reports yet\./)).toBeTruthy()
  expect(await problems()).toEqual([])
})

test('signing out leads to the start page, and only when it worked', async () => {
  const server = start('/account', { '/api/account/reports': [200, []] })
  await screen.findByText('1 of 3 used')
  click('Sign out')
  expect((await screen.findByRole('alert')).textContent).toContain('Could not reach the RepoLens server')
  server.answers['POST /api/account/sign-out'] = [204, null]
  click('Sign out')
  await heading('See what your code is hiding.')
  expect(window.location.pathname).toBe('/')
  expect(await screen.findByRole('link', { name: 'Sign in' })).toBeTruthy()
})

// --- elsewhere ---

test('a session that ended leads to the sign-in page', async () => {
  const { server } = await openReport()
  server.answers['/chat'] = [401, { detail: 'Sign in to continue.' }]
  server.answers['POST /chat'] = [401, { detail: 'Sign in to continue.' }]
  type('Question about this repository', 'Why?')
  await act(async () => click('Ask'))
  await heading('Welcome back.')
})

test('the start page and the sample stay open for everybody', async () => {
  start('/sample', { ...nobody, '/sample/report.json': [200, { ...complete }] })
  expect(await screen.findByText('It adds numbers.')).toBeTruthy()
  expect(window.location.pathname).toBe('/sample')
})

test('the chat says when few questions are left, and why there are no more', async () => {
  const few = { ...account, questions: { used: 29, limit: 30 } }
  const { server } = await openReport('Summary', complete, { '/api/account': [200, few] })
  expect(await screen.findByText('1 question left today')).toBeTruthy()
  server.answers['POST /chat'] = [429, { detail: 'You have used your 30 questions for today.' }]
  type('Question about this repository', 'Why?')
  click('Ask')
  expect((await screen.findByRole('alert')).textContent).toContain('You have used your 30 questions')
  expect(screen.getByLabelText('Question about this repository').value).toBe('Why?')
})

test('a used-up limit is explained on the start page', async () => {
  const server = start('/', { '/api/account': [200, { ...account, analyses: { used: 3, limit: 3 } }] })
  expect(await screen.findByText(/You have 0 of 3 new analyses left today\./)).toBeTruthy()
  server.answers['POST /api/analyses'] = [429, { detail: 'You have used your 3 new analyses for today.' }]
  type('GitHub repository address', 'https://github.com/a/b')
  click('Analyze repository')
  expect((await screen.findByRole('alert')).textContent).toBe('You have used your 3 new analyses for today.')
  server.answers['POST /api/analyses'] = [200, { id: 'abc', reused: true }] // one that exists is still free
  server.answers['/api/analyses/abc'] = [200, waiting]
  click('Analyze repository')
  await waitFor(() => expect(window.location.pathname).toBe('/analyzing/abc'))
})

test('the page may be open before the server is ready', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const server = start('/', { '/api/account': [502, null] })
  await act(() => vi.advanceTimersByTimeAsync(100))
  expect(screen.queryByRole('link', { name: 'Sign in' })).toBeNull()
  server.answers['/api/account'] = [200, null]
  await act(() => vi.advanceTimersByTimeAsync(2000))
  expect(screen.getByRole('link', { name: 'Sign in' })).toBeTruthy()
})
