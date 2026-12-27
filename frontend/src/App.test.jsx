import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import App from './App.jsx'
import { buildTree } from './fileTree.js'

const stage = (name, status, detail = '') => ({ name, status, detail, started_at: null, finished_at: null })
const file = (path, extra = {}) => ({ path, file_id: null, skip_reason: null, reasons: [], ...extra })
const running = {
  id: 'abc', owner: 'someone', name: 'project', commit_sha: 'a'.repeat(40), status: 'running', error: null,
  stages: [stage('download', 'running'), stage('map', 'waiting')], files: [], summary: null, usage: { calls: 0, tokens: 0 },
}
const place = (path, start = null, end = null) => ({ path, start, end })
const summary = {
  overview: [{ text: 'It adds numbers.', sources: [place('src/main.py', 3, 4)] }],
  stack: [{ text: 'Python', sources: [place('src/main.py')] }],
  setup: [],
  modules: [{ name: 'Tools', text: 'The sums.', sources: [place('src/core/tools.py', 1, 2)] }],
  reading_order: [{ path: 'src/main.py', reason: 'It starts here.' }],
}
const complete = {
  ...running,
  status: 'complete',
  stages: ['download', 'map', 'index', 'vectors', 'notes', 'summary'].map((name) => stage(name, 'done')),
  summary,
  usage: { calls: 7, tokens: 52000 },
  files: [file('src/core/tools.py', { file_id: 'F1', note: 'Adds things.' }), file('src/main.py', { file_id: 'F2' }), file('logo.png', { skip_reason: 'binary or image' })],
}
const source = {
  path: 'src/main.py', text: 'import x\n\ndef go():\n    pass\n', skip_reason: null, problem: null, reasons: ['test file'],
  symbols: [{ kind: 'function', name: 'go', qualname: 'go', start_line: 3, end_line: 4 }],
}

let answers // path ending -> [status, body]
let stream

beforeEach(() => {
  window.history.replaceState(null, '', '/')
  answers = { '/chat': [200, []] }
  vi.stubGlobal('fetch', vi.fn(async (path, options) => {
    const key = Object.keys(answers).find((ending) => path.endsWith(ending.replace('POST ', '')) && ending.startsWith('POST ') === (options?.method === 'POST'))
    if (!key) throw new TypeError('network down')
    const [status, body] = answers[key]
    return { ok: status < 400, status, json: async () => body }
  }))
  vi.stubGlobal('EventSource', class {
    constructor() { stream = this; this.close = vi.fn() }
    addEventListener(type, listener) {
      if (type === 'progress') this.send = (data) => listener({ data: JSON.stringify(data) })
      else this.fail = listener
    }
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function submit(url) {
  fireEvent.change(screen.getByLabelText('GitHub repository address'), { target: { value: url } })
  fireEvent.click(screen.getByRole('button', { name: 'Analyse' }))
}

async function openTab(name, analysis = complete) {
  answers['/api/analyses/abc'] = [200, analysis]
  window.history.replaceState(null, '', '/?analysis=abc')
  render(<App />)
  fireEvent.click(await screen.findByRole('tab', { name }))
}
const openFinished = () => openTab('Files')
const highlighted = () => within(screen.getByRole('table')).getAllByRole('row').map((row) => row.className.includes('bg-accent'))

test('shows the public-repositories notice before anything is sent', () => {
  render(<App />)
  expect(screen.getByText(/Public repositories only/)).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Analyse' }).disabled).toBe(true)
})

test('shows the reason when a repository is refused', async () => {
  answers['POST /api/analyses'] = [400, { detail: 'Repository not found, or it is private.' }]
  render(<App />)
  submit('https://github.com/a/b')
  expect((await screen.findByRole('alert')).textContent).toBe('Repository not found, or it is private.')
})

test('says so when the server is not running', async () => {
  render(<App />)
  submit('https://github.com/a/b')
  expect((await screen.findByRole('alert')).textContent).toContain('Could not reach the RepoLens server')
})

test('follows live progress until the files are ready', async () => {
  answers['POST /api/analyses'] = [201, { id: 'abc', reused: false }]
  answers['/api/analyses/abc'] = [200, running]
  render(<App />)
  submit('https://github.com/someone/project')
  expect(await screen.findByText('Download the repository')).toBeTruthy()
  expect(window.location.search).toBe('?analysis=abc')
  await vi.waitFor(() => expect(stream.send).toBeTruthy())
  expect(screen.queryByRole('tab')).toBeNull()

  answers['/api/analyses/abc'] = [200, complete]
  stream.send({ ...complete, files: undefined })
  expect(await screen.findByText('It adds numbers.')).toBeTruthy()
  expect(stream.close).toHaveBeenCalled()
})

test('says why a queued analysis has not started', async () => {
  answers['/api/analyses/abc'] = [200, { ...running, status: 'queued' }]
  window.history.replaceState(null, '', '/?analysis=abc')
  render(<App />)
  expect(await screen.findByText(/Waiting for another analysis to finish/)).toBeTruthy()
})

test('shows why an analysis failed', async () => {
  answers['/api/analyses/abc'] = [200, { ...running, status: 'failed', error: 'Too big.' }]
  window.history.replaceState(null, '', '/?analysis=abc')
  render(<App />)
  expect((await screen.findByRole('alert')).textContent).toContain('Too big.')
})

test('opens a file and highlights the chosen function', async () => {
  await openFinished()
  answers['/files/src/main.py'] = [200, source]
  fireEvent.click(screen.getByRole('button', { name: 'main.py' }))
  fireEvent.change(await screen.findByLabelText('Go to a function or class'), { target: { value: '0' } })
  const rows = within(screen.getByRole('table')).getAllByRole('row')
  expect(rows).toHaveLength(4)
  expect(highlighted()).toEqual([false, false, true, true])
  fireEvent.change(screen.getByLabelText('Go to a function or class'), { target: { value: '' } }) // back to "Go to..."
  expect(highlighted()).toEqual([false, false, false, false])
})

test('closing the code returns the keyboard to where it was', async () => {
  await openTab('Overview')
  answers['/files/src/main.py'] = [200, source]
  const link = screen.getByRole('button', { name: 'Open src/main.py:3-4' })
  link.focus()
  fireEvent.click(link)
  fireEvent.change(await screen.findByLabelText('Go to a function or class'), { target: { value: '0' } })
  const close = screen.getByRole('button', { name: 'Close this file' })
  expect(document.activeElement).toBe(link) // beside the page, the code does not take the keyboard away
  close.focus()
  fireEvent.click(close)
  expect(screen.queryByRole('table')).toBeNull()
  expect(document.activeElement).toBe(link)
})

test('on a small screen the keyboard moves to the code that covers the page', async () => {
  vi.stubGlobal('matchMedia', (query) => ({ matches: query === '(max-width: 1023px)' }))
  await openTab('Overview')
  answers['/files/src/main.py'] = [200, source]
  fireEvent.click(screen.getByRole('button', { name: 'Open src/main.py:3-4' }))
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Close this file' }))
})

test('the report can be downloaded only when the analysis has finished', async () => {
  await openTab('Overview', { ...complete, status: 'running' })
  expect(screen.queryByRole('link', { name: 'Download report' })).toBeNull()
  cleanup()
  await openTab('Overview', { ...complete, status: 'partial' })
  const link = screen.getByRole('link', { name: 'Download report' })
  expect(link.getAttribute('href')).toBe('/api/analyses/abc/report.md')
  expect(link.hasAttribute('download')).toBe(true)
})

test('the window title names the repository', async () => {
  await openTab('Overview')
  expect(document.title).toBe('someone/project - RepoLens')
  fireEvent.click(screen.getByRole('button', { name: 'New analysis' }))
  expect(document.title).toBe('RepoLens')
})

test('says when the connection is lost, until it is back', async () => {
  await openTab('Overview', { ...complete, status: 'running' })
  await vi.waitFor(() => expect(stream.fail).toBeTruthy())
  act(() => stream.fail())
  expect(screen.getByRole('alert').textContent).toContain('connection to the RepoLens server was lost')
  act(() => stream.send({ ...complete, status: 'running', files: undefined, summary: undefined }))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('the steps are shown on request', async () => {
  await openTab('Overview')
  expect(screen.queryByRole('list', { name: 'Progress' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Steps' }))
  expect(screen.getByRole('list', { name: 'Progress' }).textContent).toContain('Write the overview')
})

test('explains skipped files, and folders can be closed', async () => {
  await openFinished()
  answers['/files/logo.png'] = [200, { path: 'logo.png', text: null, skip_reason: 'binary or image', reasons: [], symbols: [] }]
  fireEvent.click(screen.getByRole('button', { name: 'logo.png' }))
  expect(await screen.findByText(/Skipped: binary or image/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'src' }))
  expect(screen.queryByRole('button', { name: 'main.py' })).toBeNull()
})

test('lists files by importance in the order the server ranked them', async () => {
  await openFinished()
  fireEvent.click(screen.getByRole('button', { name: 'By importance' }))
  const names = within(screen.getByRole('list', { name: 'Files by importance' })).getAllByRole('button').map((button) => button.textContent)
  expect(names).toEqual(['1. src/core/tools.pyAdds things.', '2. src/main.py'])
})

test('buildTree nests folders and sorts by name', () => {
  const tree = buildTree([file('b/y/2.js'), file('b/1.js'), file('a.js')])
  expect(tree.files.map((f) => f.name)).toEqual(['a.js'])
  expect(tree.folders[0].folders[0].files[0].name).toBe('2.js')
})

// --- overview ---

test('a source in the overview opens the code at its lines', async () => {
  await openTab('Overview')
  answers['/files/src/main.py'] = [200, source]
  const link = screen.getByRole('button', { name: 'Open src/main.py:3-4' })
  fireEvent.click(link)
  await screen.findByRole('table')
  expect(highlighted()).toEqual([false, false, true, true])
  expect(link.getAttribute('aria-pressed')).toBe('true')
  fireEvent.keyDown(window, { key: 'Escape' })
  expect(screen.queryByRole('table')).toBeNull()
})

test('files can be read while the overview is still being written', async () => {
  const stages = [stage('map', 'done'), stage('index', 'done'), stage('summary', 'running')]
  await openTab('Overview', { ...complete, status: 'running', summary: null, stages })
  expect(screen.getByText(/Writing the overview/)).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'Files' }))
  expect(screen.getByRole('button', { name: 'main.py' })).toBeTruthy()
})

test('a partial result says what is missing and can be run again', async () => {
  const stages = [stage('map', 'done'), stage('index', 'done'), stage('summary', 'failed', 'No model could answer.')]
  await openTab('Overview', { ...complete, status: 'partial', summary: null, stages })
  expect(screen.getByText(/Not finished: write the overview/)).toBeTruthy()
  expect(screen.getAllByText('No model could answer.').length).toBeGreaterThan(0)
  answers['POST /api/analyses'] = [201, { id: 'new', reused: false }]
  answers['/api/analyses/new'] = [200, running]
  fireEvent.click(screen.getByRole('button', { name: 'Run it again' }))
  await vi.waitFor(() => expect(window.location.search).toBe('?analysis=new'))
  const [, options] = fetch.mock.calls.find(([, sent]) => sent?.method === 'POST')
  expect(JSON.parse(options.body).url).toBe('https://github.com/someone/project')
})

// --- chat ---

const answered = (answer, extra = {}) => ({ id: 1, question: 'How?', answer, citations: [place('src/main.py', 3, 4)], answered: true, ...extra })

function ask(text) {
  fireEvent.change(screen.getByLabelText('Question about this repository'), { target: { value: text } })
  fireEvent.keyDown(screen.getByLabelText('Question about this repository'), { key: 'Enter' })
}

const showAnswers = async () => fireEvent.click(await screen.findByRole('button', { name: /^(Answers|Examples)/ }))

test('a question can be asked from every tab, and the page being read stays', async () => {
  await openTab('Overview')
  answers['POST /chat'] = [201, answered('It adds ⟦1⟧.')]
  for (const name of ['Overview', 'Files', 'Architecture', 'Explanation', 'Review']) {
    fireEvent.click(screen.getByRole('tab', { name }))
    expect(screen.getByLabelText('Question about this repository').disabled).toBe(false)
  }
  ask('How?')
  await screen.findByRole('button', { name: /^Source 1/ })
  expect(screen.getByRole('tab', { name: 'Review' }).getAttribute('aria-selected')).toBe('true')
  fireEvent.click(screen.getByRole('button', { name: 'Hide' }))
  expect(screen.queryByRole('list', { name: 'Conversation' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Answers 1' }))
  expect(screen.getByRole('list', { name: 'Conversation' }).textContent).toContain('It adds')
})

test('questions wait until the code is searchable, and then show earlier ones', async () => {
  answers['/chat'] = [200, [answered('An earlier answer.')]]
  const stages = [stage('map', 'done'), stage('index', 'running')]
  await openTab('Files', { ...complete, status: 'running', stages })
  const box = screen.getByLabelText('Question about this repository')
  expect([box.disabled, box.placeholder]).toEqual([true, 'Preparing the search'])
  await vi.waitFor(() => expect(stream.send).toBeTruthy())
  answers['/api/analyses/abc'] = [200, complete]
  stream.send({ ...complete, files: undefined, summary: undefined })
  await vi.waitFor(() => expect(box.disabled).toBe(false))
  expect(box.placeholder).toBe('Ask about the code')
  expect(await screen.findByRole('button', { name: 'Answers 1' })).toBeTruthy()
})

test('an example question is sent with one click', async () => {
  await openTab('Overview')
  answers['POST /chat'] = [201, answered('In main ⟦1⟧.', { question: 'Where does the program start?' })]
  await showAnswers()
  fireEvent.click(screen.getByRole('button', { name: 'Where does the program start?' }))
  await screen.findByRole('button', { name: /^Source 1/ })
  const [, options] = fetch.mock.calls.find(([, sent]) => sent?.method === 'POST')
  expect(JSON.parse(options.body).question).toBe('Where does the program start?')
})

test('an answer shows its sources, and a source opens the code', async () => {
  await openTab('Overview')
  answers['POST /chat'] = [201, answered('It calls `go` ⟦1⟧.')]
  answers['/files/src/main.py'] = [200, source]
  ask('How?')
  expect(await screen.findByText('Reading the code')).toBeTruthy()
  fireEvent.click(await screen.findByRole('button', { name: 'Source 1: open src/main.py, lines 3 to 4' }))
  await screen.findByRole('table')
  expect(highlighted()).toEqual([false, false, true, true])
  expect(screen.getByRole('list', { name: 'Sources' }).textContent).toBe('Open 1. src/main.py:3-4')
})

test('a hostile answer cannot add HTML, links or images', async () => {
  const hostile = 'Hi <img src=x onerror=alert(1)> <script>alert(1)</script> [click](https://evil.example) ![p](https://evil.example/p.png) ⟦1⟧ ⟦9⟧'
  answers['/chat'] = [200, [answered(hostile)]]
  await openTab('Overview')
  await showAnswers()
  await screen.findByRole('button', { name: /^Source 1/ })
  const chat = screen.getByRole('list', { name: 'Conversation' })
  expect(chat.querySelectorAll('img, a, script')).toHaveLength(0)
  expect(within(chat).queryByRole('button', { name: /^Source 9/ })).toBeNull()
  expect(chat.textContent).toContain('click')
})

test('when no model answers, the question can be sent again', async () => {
  await openTab('Overview')
  answers['POST /chat'] = [503, { detail: 'No chat model can answer right now.' }]
  ask('How does it work?')
  expect((await screen.findByRole('alert')).textContent).toBe('No chat model can answer right now.')
  expect(screen.getByLabelText('Question about this repository').value).toBe('How does it work?')
})

test('an unanswered question has no sources', async () => {
  answers['/chat'] = [200, [answered('The code does not show it.', { answered: false, citations: [] })]]
  await openTab('Overview')
  await showAnswers()
  expect(await screen.findByText('The code does not show it.')).toBeTruthy()
  expect(screen.queryByRole('list', { name: 'Sources' })).toBeNull()
})

test('arrow keys move between tabs', async () => {
  await openTab('Overview')
  fireEvent.keyDown(screen.getByRole('tab', { name: 'Overview' }), { key: 'ArrowLeft' })
  expect(screen.getByRole('tab', { name: 'Review' }).getAttribute('aria-selected')).toBe('true')
  expect(document.activeElement.textContent).toBe('Review')
})

test('the architecture tab explains itself while the diagram is being made', async () => {
  const stages = [...complete.stages, stage('architecture', 'running')]
  await openTab('Architecture', { ...complete, status: 'running', stages, architecture: null })
  expect(screen.getByRole('tabpanel', { name: 'Architecture' }).textContent).toContain('Choosing the main parts')
  cleanup()
  const failed = [...complete.stages, stage('architecture', 'failed', 'No model answered.')]
  await openTab('Architecture', { ...complete, status: 'partial', stages: failed, architecture: null })
  expect(screen.getByRole('tabpanel', { name: 'Architecture' }).textContent).toContain('No model answered.')
  expect(screen.getByText(/Not finished:/).textContent).toContain('draw the architecture')
})

test('no screen has accessibility problems', async () => {
  answers['/chat'] = [200, [answered('It adds ⟦1⟧.')]]
  answers['/files/src/main.py'] = [200, source]
  await openTab('Overview')
  fireEvent.click(screen.getByRole('button', { name: 'Open src/main.py:3-4' }))
  await screen.findByRole('table')
  await showAnswers()
  expect(await problems()).toEqual([])
  fireEvent.click(screen.getByRole('tab', { name: 'Files' }))
  expect(await problems()).toEqual([])
  cleanup()

  answers['/api/analyses/abc'] = [200, { ...running, status: 'failed', error: 'Too big.' }]
  render(<App />)
  await screen.findByRole('alert')
  expect(await problems()).toEqual([])
})

test('the keyboard can go straight to the question box', async () => {
  await openTab('Overview')
  fireEvent.click(screen.getByRole('button', { name: 'Go to the question box' }))
  expect(document.activeElement).toBe(screen.getByLabelText('Question about this repository'))
})
