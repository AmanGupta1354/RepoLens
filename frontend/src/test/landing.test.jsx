import { act, cleanup, fireEvent, screen } from '@testing-library/react'
import { readFileSync } from 'node:fs'
import { expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import { click, complete, open, startServer, waiting } from './fakes.jsx'

const provider = (name, usable, enabled = true) => ({
  name, enabled, usable, reason: usable ? null : enabled ? `${name.toUpperCase()}_API_KEY is not set in .env` : 'disabled in config.yaml',
})
const start = (...providers) => {
  const server = startServer({ '/api/health': [200, { providers }] })
  open('/')
  return server
}
const submit = (url) => {
  fireEvent.change(screen.getByLabelText('GitHub repository address'), { target: { value: url } })
  click('Analyze repository')
}

test('says what is sent where before anything is sent', () => {
  start()
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('See what your code is hiding.')
  expect(screen.getByText('Public repositories only: free LLM providers may use submitted code.')).toBeTruthy()
  expect(screen.getByText('A full analysis takes 5 to 10 minutes.')).toBeTruthy()
})

test.each(['', 'hello', 'http://github.com/a/b', 'https://github.com/a', 'https://github.com/a/b/tree/main', 'https://evil.example/a/b'])(
  'the address %j is refused without asking the server',
  (address) => {
    const server = start()
    submit(address)
    expect(screen.getByRole('alert').textContent).toContain('https://github.com/owner/repo')
    expect(screen.getByLabelText('GitHub repository address').getAttribute('aria-invalid')).toBe('true')
    expect(server.posted()).toEqual([])
  },
)

test('a good address starts an analysis and shows its progress', async () => {
  const server = start()
  server.answers['POST /api/analyses'] = [201, { id: 'abc', reused: false }]
  server.answers['/api/analyses/abc'] = [200, waiting]
  submit(' https://github.com/someone/project ')
  expect(await screen.findByRole('heading', { name: 'Going through your files' })).toBeTruthy()
  expect(window.location.pathname).toBe('/analyzing/abc')
  expect(server.posted()).toEqual([['/api/analyses', { url: 'https://github.com/someone/project' }]])
})

test('shows why a repository was refused, or that the server is not running', async () => {
  const server = start()
  server.answers['POST /api/analyses'] = [400, { detail: 'Repository not found, or it is private.' }]
  submit('https://github.com/a/b')
  expect((await screen.findByRole('alert')).textContent).toBe('Repository not found, or it is private.')
  delete server.answers['POST /api/analyses']
  submit('https://github.com/a/b')
  await vi.waitFor(() => expect(screen.getByRole('alert').textContent).toContain('Could not reach the RepoLens server'))
})

test('nothing is said about the setup when everything works', async () => {
  start(provider('groq', true), provider('ollama', false, false)) // ollama is optional
  await vi.waitFor(() => expect(fetch).toHaveBeenCalled())
  await act(() => new Promise((done) => setTimeout(done)))
  expect(screen.queryByRole('status')).toBeNull()
})

test('says which key is missing, and what works without it', async () => {
  start(provider('groq', true), provider('gemini', false))
  expect((await screen.findByRole('status')).textContent).toMatch(/^Some AI models cannot be used\. GEMINI_API_KEY is not set in \.env\./)
  cleanup()
  start(provider('groq', false), provider('gemini', false), provider('ollama', false, false))
  const text = (await screen.findByRole('status')).textContent
  expect(text).toMatch(/^No AI model can be used yet\./)
  expect(text).toContain('list of files')
  expect(text).not.toContain('config.yaml')
})

test('says so when the server is not running, until it is', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const server = startServer()
  delete server.answers['/api/health']
  open('/')
  await vi.waitFor(() => expect(screen.getByRole('status').textContent).toMatch(/^Could not reach the RepoLens server\./))
  server.answers['/api/health'] = [200, { providers: [provider('groq', true)] }]
  await act(() => vi.advanceTimersByTimeAsync(2000))
  expect(screen.queryByRole('status')).toBeNull()
})

test('the picture shows one real finding, and does not call anything proven', () => {
  start()
  const picture = screen.getByRole('img', { name: /Three layers from a real analysis/ })
  const { finding, files } = JSON.parse(readFileSync('src/data/repolens.json', 'utf8')).picture
  expect(files).toContain(finding.path)
  expect(picture.querySelectorAll('.traced')).toHaveLength(3) // once in every layer
  expect(picture.textContent).toContain(finding.title)
  expect(document.body.textContent).not.toMatch(/proven bugs/i)
  expect(document.body.textContent).toContain('Nothing is executed, so no finding is proven.')
})

test('an old link still opens its report', async () => {
  startServer({ '/api/analyses/abc': [200, complete] })
  open('/?analysis=abc')
  expect(await screen.findByText('It adds numbers.')).toBeTruthy()
  expect(window.location.pathname).toBe('/report/abc')
})

test('an unknown address says so', async () => {
  startServer()
  open('/nothing/here')
  expect(screen.getByRole('heading', { name: 'There is no page here.' })).toBeTruthy()
  expect(await problems()).toEqual([])
})

test('the start page has no accessibility problems', async () => {
  start(provider('groq', false))
  await screen.findByRole('status')
  expect(await problems()).toEqual([])
  submit('hello')
  expect(await problems()).toEqual([])
})
