import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import App from './App.jsx'
import { EXAMPLES, linkTo } from './examples.js'

const provider = (name, usable, enabled = true) => ({
  name, enabled, usable, reason: usable ? null : enabled ? `${name.toUpperCase()}_API_KEY is not set in .env` : 'disabled in config.yaml',
})

function open(...providers) {
  const health = { status: 'ok', providers, scanners: [] }
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => health })))
  render(<App />)
}
const marked = () => [...document.querySelectorAll('.marked')].map((line) => line.textContent.trimEnd())

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('nothing is said about the setup when everything works', async () => {
  open(provider('groq', true), provider('ollama', false, false)) // ollama is optional
  await vi.waitFor(() => expect(fetch).toHaveBeenCalled())
  await new Promise((done) => setTimeout(done))
  expect(screen.queryByRole('status')).toBeNull()
})

test('says which key is missing, and what works without it', async () => {
  open(provider('groq', true), provider('gemini', false))
  expect((await screen.findByRole('status')).textContent).toMatch(/^Some AI models cannot be used\. GEMINI_API_KEY is not set in \.env\./)
  cleanup()
  open(provider('groq', false), provider('gemini', false), provider('ollama', false, false))
  const text = (await screen.findByRole('status')).textContent
  expect(text).toMatch(/^No AI model can be used yet\./)
  expect(text).toContain('file tree')
  expect(text).not.toContain('config.yaml')
})

test('says so when the server is not running, until it is', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
  render(<App />)
  await vi.waitFor(() => expect(screen.getByRole('status').textContent).toMatch(/^Could not reach the RepoLens server\./))
  fetch.mockImplementation(async () => ({ ok: true, status: 200, json: async () => ({ providers: [provider('groq', true)] }) }))
  await act(() => vi.advanceTimersByTimeAsync(2000))
  expect(screen.queryByRole('status')).toBeNull()
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('an example shows its statement and marks the lines behind it', () => {
  open()
  expect(marked()).toHaveLength(8)
  fireEvent.click(screen.getByRole('button', { name: 'It throws out false alarms' }))
  expect(marked()).toEqual(['22  return { svg: DOMPurify.sanitize(svg, ONLY_SHAPES), width }'])
  expect(screen.getByText(/Semgrep reported/).hidden).toBe(false)
  expect(screen.getByText(/asks/).closest('p').hidden).toBe(true)
  expect(screen.getByRole('link', { name: 'See it on GitHub' }).getAttribute('href')).toBe(linkTo(EXAMPLES[2]))
})

test('every example marks lines that it shows', () => {
  for (const { start, end, firstLine, code } of EXAMPLES) {
    expect(code).toHaveLength(8) // so the page does not jump when another one is chosen
    expect(start).toBeGreaterThanOrEqual(firstLine)
    expect(end).toBeLessThan(firstLine + code.length)
  }
  expect(linkTo(EXAMPLES[0])).toMatch(/\/blob\/[0-9a-f]{40}\/backend\/repolens\/api\/analyses\.py#L116-L123$/)
  expect(linkTo(EXAMPLES[1])).toMatch(/api\.js#L19$/)
})

test('the start page has no accessibility problems', async () => {
  open(provider('groq', false))
  await screen.findByRole('status')
  expect(await problems()).toEqual([])
})
