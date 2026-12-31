// A made-up server, screen and analysis for the tests. Nothing here touches the network.
import { fireEvent, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import { BrowserRouter } from 'react-router'
import { vi } from 'vitest'
import App from '../App.jsx'
import { IndexContext } from '../report/Page.jsx'

// --- data ---

export const place = (path, start = null, end = start) => ({ path, start, end })
export const stage = (name, status, detail = '') => ({ name, status, detail, started_at: null, finished_at: null })
export const file = (path, extra = {}) => ({ path, file_id: null, skip_reason: null, size: 100, note: null, reasons: [], ...extra })
export const finding = (id, extra = {}) => ({
  id, label: 'LIKELY', verified: false, path: 'app/tools.py', start: 7, end: 8, quote: 'def half(x):\n    return x / 0',
  kind: 'bug', severity: 'high', title: `Problem ${id}`, explanation: 'It always fails.', suggestion: 'Divide by 2.',
  sources: [{ by: 'Model review', title: `Problem ${id}` }], model: 'kimi', check: null, ...extra,
})

export const account = {
  email: 'reader@example.com', analyses: { used: 1, limit: 3 }, questions: { used: 2, limit: 30 }, resets_at: '2026-01-03T00:00:00+00:00', recovery_code: null,
}

export const STAGES = ['download', 'secrets', 'parse', 'map', 'index', 'vectors', 'notes', 'explanation', 'architecture', 'scan', 'summary', 'review', 'verify']

export const summary = {
  overview: [{ text: 'It adds numbers.', sources: [place('src/main.py', 3, 4)] }],
  stack: [{ text: 'Python', sources: [place('src/main.py')] }],
  setup: [],
  modules: [{ name: 'Tools', text: 'The sums.', sources: [place('src/core/tools.py', 1, 2)] }],
  reading_order: [{ path: 'src/main.py', reason: 'It starts here.' }],
}
export const review = {
  findings: [
    finding('R1', { path: 'src/main.py', start: 3, end: 4, quote: 'def go():\n    pass', severity: 'low' }),
    finding('R2', { path: 'src/core/tools.py', severity: 'high' }),
    finding('R3', { path: 'src/main.py', start: 1, end: 1, quote: 'import x', label: 'DESIGN NOTE', severity: 'medium' }),
    finding('R4', { path: 'src/main.py', label: 'REJECTED' }),
  ],
  reviewed: ['src/main.py'], partly_reviewed: [], not_reviewed: [], scanners: [],
}
export const waiting = {
  id: 'abc', owner: 'someone', name: 'project', commit_sha: 'a'.repeat(40), created_at: '2026-01-02T10:00:00+00:00', status: 'running', error: null,
  stages: STAGES.map((name) => stage(name, 'waiting')), files: [],
  summary: null, architecture: null, explanation: null, review: null, usage: { calls: 0, tokens: 0 },
}
export const complete = {
  ...waiting,
  status: 'complete', summary, review,
  stages: STAGES.map((name) => stage(name, 'done')),
  files: [
    file('src/core/tools.py', { file_id: 'F1', note: 'Adds things.' }),
    file('src/main.py', { file_id: 'F2' }),
    file('logo.png', { skip_reason: 'binary or image' }),
  ],
}
export const withStages = (analysis, changes) => ({
  ...analysis,
  stages: analysis.stages.map((one) => (one.name in changes ? stage(one.name, ...[changes[one.name]].flat()) : one)),
})
export const source = {
  path: 'src/main.py', text: 'import x\n\ndef go():\n    pass\n', skip_reason: null, problem: null, note: null, reasons: ['test file'],
  symbols: [{ kind: 'function', name: 'go', qualname: 'go', start_line: 3, end_line: 4 }],
}

// --- server ---

// Someone is signed in, unless `answers` says otherwise.
// `answers` maps the end of an address, with "POST " in front of it for changes, to [status, body].
export function startServer(answers = {}) {
  const server = { answers: { '/chat': [200, []], '/api/account': [200, account], '/api/health': [200, { status: 'ok', providers: [], scanners: [] }], ...answers }, stream: null }
  vi.stubGlobal('fetch', vi.fn(async (path, options) => {
    const isPost = options?.method === 'POST'
    const key = Object.keys(server.answers).find((one) => one.startsWith('POST ') === isPost && path.endsWith(one.replace('POST ', '')))
    if (!key) throw new TypeError('network down')
    const [status, body] = server.answers[key]
    return { ok: status < 400, status, json: async () => body }
  }))
  vi.stubGlobal('EventSource', class {
    constructor() {
      server.stream = this
      this.close = vi.fn()
    }
    addEventListener(type, listener) {
      if (type === 'progress') this.send = ({ files, summary, review, ...progress }) => listener({ data: JSON.stringify(progress) })
      else this.fail = listener
    }
  })
  server.posted = () => fetch.mock.calls.filter(([, options]) => options?.method === 'POST').map(([path, { body }]) => [path, JSON.parse(body)])
  return server
}

// --- screen ---

export function useScreen(width, { still = false } = {}) {
  const matches = (query) => (query.includes('reduced-motion') ? still : width >= Number(query.match(/min-width: (\d+)px/)[1]))
  vi.stubGlobal('matchMedia', (query) => ({ matches: matches(query), addEventListener() {}, removeEventListener() {} }))
}

// Shows one tab of the report together with its contents, which stand outside the tab.
export function WithIndex({ children }) {
  const [box, setBox] = useState(null)
  return (
    <>
      <div ref={setBox} />
      <IndexContext value={{ box, onJump: () => {} }}>{children}</IndexContext>
    </>
  )
}

export function open(address) {
  window.history.replaceState(null, '', address)
  return render(<BrowserRouter><App /></BrowserRouter>)
}

export async function openReport(tab = 'Summary', analysis = complete, answers = {}) {
  const server = startServer({ '/api/analyses/abc': [200, analysis], '/files/src/main.py': [200, source], ...answers })
  const view = open('/report/abc')
  fireEvent.click(await screen.findByRole('tab', { name: new RegExp(`^${tab}`) }))
  return { server, ...view }
}

export const button = (name) => screen.getByRole('button', { name })
export const click = (name) => fireEvent.click(button(name))
export const markedLines = () => within(screen.getByRole('table')).getAllByRole('row').map((row) => row.className.includes('marked'))
