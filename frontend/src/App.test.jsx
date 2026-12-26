import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App.jsx'
import { buildTree } from './fileTree.js'

const stage = (name, status, detail = '') => ({ name, status, detail, started_at: null, finished_at: null })
const file = (path, extra = {}) => ({ path, file_id: null, skip_reason: null, reasons: [], ...extra })
const running = {
  id: 'abc', owner: 'someone', name: 'project', commit_sha: 'a'.repeat(40), status: 'running', error: null,
  stages: [stage('download', 'running'), stage('parse', 'waiting')], files: [],
}
const complete = {
  ...running,
  status: 'complete',
  stages: [stage('download', 'done', '2 files read, 1 skipped'), stage('parse', 'done')],
  files: [file('src/core/tools.py', { file_id: 'F1' }), file('src/main.py', { file_id: 'F2' }), file('logo.png', { skip_reason: 'binary or image' })],
}
const source = {
  path: 'src/main.py', text: 'import x\n\ndef go():\n    pass\n', skip_reason: null, problem: null, reasons: ['test file'],
  symbols: [{ kind: 'function', name: 'go', qualname: 'go', start_line: 3, end_line: 4 }],
}

let answers // path ending -> [status, body]
let stream

beforeEach(() => {
  window.history.replaceState(null, '', '/')
  answers = {}
  vi.stubGlobal('fetch', vi.fn(async (path) => {
    const key = Object.keys(answers).find((ending) => path.endsWith(ending))
    if (!key) throw new TypeError('network down')
    const [status, body] = answers[key]
    return { ok: status < 400, status, json: async () => body }
  }))
  vi.stubGlobal('EventSource', class {
    constructor() { stream = this; this.close = vi.fn() }
    addEventListener(_, listener) { this.send = (data) => listener({ data: JSON.stringify(data) }) }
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

async function openFinished() {
  answers['/api/analyses/abc'] = [200, complete]
  window.history.replaceState(null, '', '/?analysis=abc')
  render(<App />)
  await screen.findByRole('navigation', { name: 'Files' })
}

test('shows the public-repositories notice before anything is sent', () => {
  render(<App />)
  expect(screen.getByText(/Public repositories only/)).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Analyse' }).disabled).toBe(true)
})

test('shows the reason when a repository is refused', async () => {
  answers['/api/analyses'] = [400, { detail: 'Repository not found, or it is private.' }]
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
  answers['/api/analyses'] = [201, { id: 'abc', reused: false }]
  answers['/api/analyses/abc'] = [200, running]
  render(<App />)
  submit('https://github.com/someone/project')
  expect(await screen.findByText('Download the repository')).toBeTruthy()
  expect(window.location.search).toBe('?analysis=abc')
  await vi.waitFor(() => expect(stream.send).toBeTruthy())
  expect(screen.queryByRole('navigation', { name: 'Files' })).toBeNull()

  answers['/api/analyses/abc'] = [200, complete]
  stream.send({ ...complete, files: undefined })
  expect(await screen.findByRole('button', { name: 'main.py' })).toBeTruthy()
  expect(stream.close).toHaveBeenCalled()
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
  expect(rows.map((row) => row.className.includes('bg-accent'))).toEqual([false, false, true, true])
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
  expect(names).toEqual(['1. src/core/tools.py', '2. src/main.py'])
})

test('buildTree nests folders and sorts by name', () => {
  const tree = buildTree([file('b/y/2.js'), file('b/1.js'), file('a.js')])
  expect(tree.files.map((f) => f.name)).toEqual(['a.js'])
  expect(tree.folders[0].folders[0].files[0].name).toBe('2.js')
})
