import { act, cleanup, fireEvent, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import { button, click, complete, finding, markedLines, open, openReport, place, source, stage, startServer, useScreen, waiting, withStages } from './fakes.jsx'

const QUESTION = 'Question about this repository'
const selected = () => screen.getByRole('tab', { selected: true }).textContent
const tree = () => within(screen.getByRole('heading', { name: 'All files' }).closest('section'))
const contents = () => within(screen.getByRole('navigation', { name: 'On this page' }))
const entries = () => contents().getAllByRole('button').map((entry) => entry.textContent)
const shownFindings = () => within(screen.getByRole('tabpanel')).queryAllByRole('heading', { level: 3 }).map((title) => title.textContent)

// --- tabs, files and code ---

test('the tabs work with the arrow keys, and the address keeps the tab', async () => {
  await openReport()
  fireEvent.keyDown(screen.getByRole('tab', { name: 'Summary' }), { key: 'ArrowRight' })
  expect(selected()).toBe('Architecture')
  expect(document.activeElement).toBe(screen.getByRole('tab', { selected: true }))
  expect(window.location.search).toBe('?tab=architecture')
})

test('the review tab, the tree and the map count the same findings', async () => {
  await openReport('Files')
  expect(screen.getByRole('tab', { name: /^Review/ }).textContent).toBe('Review3 findings') // not the rejected one
  expect(tree().getByRole('button', { name: 'Show 2 findings in src/main.py' })).toBeTruthy()
  expect(tree().getByRole('button', { name: 'Show 1 finding in src/core/tools.py' })).toBeTruthy()
})

test('the number beside a file shows only its findings, until all are wanted again', async () => {
  await openReport('Files')
  fireEvent.click(tree().getByRole('button', { name: 'Show 2 findings in src/main.py' }))
  expect(selected()).toMatch(/^Review/)
  expect(shownFindings()).toEqual(['Problem R1', 'Problem R3', 'Problem R4'])
  click('Show all findings')
  expect(shownFindings()).toEqual(['Problem R2', 'Problem R1', 'Problem R3', 'Problem R4'])
})

test('a file opens over the report, and names its findings', async () => {
  await openReport('Files')
  tree().getByRole('button', { name: 'main.py' }).focus()
  fireEvent.click(document.activeElement)
  const go = await screen.findByLabelText('Go to a function or class')
  expect(markedLines()).toEqual([false, false, false, false])
  fireEvent.change(go, { target: { value: '0' } })
  expect(markedLines()).toEqual([false, false, true, true])
  fireEvent.change(go, { target: { value: '' } })
  expect(markedLines()).toEqual([false, false, false, false])
  const findings = within(screen.getByRole('list', { name: 'Findings in this file' })).getAllByRole('button')
  expect(findings.map((one) => one.textContent)).toEqual(['Medium Problem R3:1', 'Low Problem R1:3-4'])
  fireEvent.click(findings[0])
  expect(markedLines()).toEqual([true, false, false, false])
  fireEvent.keyDown(window, { key: 'Escape' })
  expect(document.activeElement).toBe(tree().getByRole('button', { name: 'main.py' })) // the reader goes on where they were
})

test('a source opens its lines, and closing gives the keyboard back', async () => {
  await openReport()
  const link = button('Open src/main.py:3-4')
  link.focus()
  fireEvent.click(link)
  await screen.findByRole('table')
  expect(markedLines()).toEqual([false, false, true, true])
  expect(document.activeElement).toBe(button('Close this file'))
  expect(link.getAttribute('aria-pressed')).toBe('true')
  fireEvent.keyDown(window, { key: 'Escape' })
  expect(screen.queryByRole('table')).toBeNull()
  expect(document.activeElement).toBe(link)
})

test('skipped files say why, and folders can be closed', async () => {
  const skipped = { path: 'logo.png', text: null, skip_reason: 'binary or image', reasons: [], symbols: [] }
  await openReport('Files', complete, { '/files/logo.png': [200, skipped] })
  click('logo.png')
  expect(await screen.findByText(/Skipped: binary or image/)).toBeTruthy()
  fireEvent.click(tree().getByRole('button', { name: /^src/ }))
  expect(tree().queryByRole('button', { name: 'main.py' })).toBeNull()
  expect(tree().getByRole('button', { name: /^src/ }).textContent).toBe('src3 findings inside') // still visible from outside
})

test('the main files are listed by importance, in the order of the server', async () => {
  await openReport('Files')
  const names = within(screen.getByRole('list', { name: 'Files by importance' })).getAllByRole('listitem').map((item) => item.textContent)
  expect(names).toEqual(['1. src/core/tools.pyAdds things.1', '2. src/main.py2'])
})

test('a file that cannot be loaded says so', async () => {
  await openReport('Summary', complete, { '/files/src/main.py': [404, { detail: 'There is no such file.' }] })
  click('Open src/main.py:3-4')
  expect((await screen.findByRole('alert')).textContent).toBe('There is no such file.')
})

// --- the contents on the left ---

test('the left column lists the contents of the open tab, and only of that one', async () => {
  await openReport()
  expect(entries()).toEqual(['What it does', 'Main parts', 'Built with', 'Set it up', 'Where to start reading'])
  fireEvent.click(contents().getByRole('button', { name: 'Main parts' }))
  expect(entries()).toContain('Tools') // the parts of the section being read
  fireEvent.click(screen.getByRole('tab', { name: 'Files' }))
  expect(entries()).toEqual(['Main files', 'All files'])
  fireEvent.click(screen.getByRole('tab', { name: 'Summary' }))
  expect(contents().getByRole('button', { name: 'Main parts' }).getAttribute('aria-current')).toBe('location') // as it was left
})

test('an entry leads to its section even while code covers the page', async () => {
  await openReport()
  click('Open src/main.py:3-4')
  await screen.findByRole('table')
  fireEvent.click(contents().getByRole('button', { name: 'Built with' }))
  expect(screen.queryByRole('table')).toBeNull()
  expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Built with' }).closest('section'))
})

// --- the state of the analysis ---

test('the finished parts can be read while the others are still being made', async () => {
  const analysis = withStages({ ...complete, status: 'running', summary: null, architecture: null }, { summary: 'running', architecture: 'running', review: 'waiting' })
  await openReport('Summary', analysis)
  expect(screen.getByText(/The summary is written last/)).toBeTruthy()
  expect(screen.getByText(/Still working/).textContent).toContain('map the architecture')
  expect(screen.getByRole('link', { name: 'See the progress' }).getAttribute('href')).toBe('/analyzing/abc')
  expect(screen.queryByRole('button', { name: 'Download PDF' })).toBeNull()
  expect(screen.getByRole('complementary', { name: 'Contents' }).textContent).toContain('The contents of this tab appear here.')
  fireEvent.click(screen.getByRole('tab', { name: 'Files' }))
  expect(tree().getByRole('button', { name: 'main.py' })).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'Architecture' }))
  expect(screen.getByRole('tabpanel', { name: 'Architecture' }).textContent).toContain('Choosing the main parts')
})

test('a partial result says what is missing, and can be downloaded and run again', async () => {
  const analysis = withStages({ ...complete, status: 'partial', summary: null }, { summary: ['failed', 'No model could answer.'] })
  const { server } = await openReport('Summary', analysis)
  expect(screen.getByText(/This result is partial/).textContent).toContain('Not finished: write the summary.')
  expect(screen.getByText('No model could answer.')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Download PDF' })).toBeTruthy()
  server.answers['POST /api/analyses'] = [201, { id: 'new', reused: false }]
  server.answers['/api/analyses/new'] = [200, { ...waiting, id: 'new' }]
  click('Run it again')
  await vi.waitFor(() => expect(window.location.pathname).toBe('/analyzing/new'))
  expect(server.posted()).toEqual([['/api/analyses', { url: 'https://github.com/someone/project' }]])
})

test('the report is downloaded as a PDF, and the button says when it is not ready or did not work', async () => {
  const saved = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
    saved.push([this.href, this.download])
  })
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:pdf', revokeObjectURL: () => {} }))
  const { server } = await openReport()
  let finish
  const waitingForIt = new Promise((resolve) => (finish = resolve))
  const pdf = {
    ok: true, status: 200, blob: () => waitingForIt,
    headers: new Headers({ 'content-disposition': 'attachment; filename="someone-project-aaaaaaa.pdf"' }),
  }
  fetch.mockImplementationOnce(async () => pdf)
  click('Download PDF')
  const button = await screen.findByRole('button', { name: 'Making PDF' })
  expect(fetch.mock.lastCall[0]).toBe('/api/analyses/abc/report.pdf')
  fireEvent.click(button) // a second click does not start it again
  await act(async () => finish(new Blob()))
  expect(saved).toEqual([['blob:pdf', 'someone-project-aaaaaaa.pdf']])

  server.answers['/report.pdf'] = [500, null]
  click('Download PDF')
  expect((await screen.findByRole('alert')).textContent).toContain('had a problem (error 500)')
  expect(saved).toHaveLength(1)
  expect(await problems()).toEqual([])
})

test('a cancelled analysis shows only what was ready', async () => {
  const stopped = withStages({ ...complete, status: 'cancelled', error: 'You cancelled this analysis.', review: null, architecture: null }, {
    architecture: ['failed', 'Stopped before it finished'], review: 'waiting', verify: 'waiting',
  })
  await openReport('Review', stopped)
  expect(screen.getByText(/You cancelled this analysis\. Only what was ready is shown/)).toBeTruthy()
  expect(screen.getByText('The code could not be reviewed.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Download PDF' })).toBeNull()
})

test('says when the connection is lost, until it is back', async () => {
  const { server } = await openReport('Summary', { ...complete, status: 'running' })
  await vi.waitFor(() => expect(server.stream.fail).toBeTruthy())
  act(() => server.stream.fail())
  expect(screen.getByRole('alert').textContent).toContain('connection to the RepoLens server was lost')
  act(() => server.stream.send({ ...complete, status: 'running' }))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('an analysis from an older version, without the newer parts, still opens', async () => {
  const { architecture, explanation, review, ...old } = complete
  await openReport('Review', { ...old, stages: old.stages.filter(({ name }) => !['architecture', 'explanation', 'scan', 'review', 'verify'].includes(name)), architecture: null, explanation: null, review: null })
  expect(screen.getByRole('tab', { name: 'Review' })).toBeTruthy() // no number
  for (const name of ['Architecture', 'Explanation']) fireEvent.click(screen.getByRole('tab', { name }))
  expect(screen.getByText('The detailed explanation could not be written.')).toBeTruthy()
})

test('an unknown report says so, and the title names the repository', async () => {
  startServer({ '/api/analyses/abc': [404, { detail: 'This analysis does not exist.' }] })
  open('/report/abc')
  expect((await screen.findByRole('alert')).textContent).toBe('This analysis does not exist.')
  cleanup()
  await openReport()
  await vi.waitFor(() => expect(document.title).toBe('someone/project - RepoLens'))
})

// --- chat ---

const answered = (answer, extra = {}) => ({ id: 1, question: 'How?', answer, citations: [place('src/main.py', 3, 4)], answered: true, ...extra })
const ask = (text) => {
  fireEvent.change(screen.getByLabelText(QUESTION), { target: { value: text } })
  fireEvent.keyDown(screen.getByLabelText(QUESTION), { key: 'Enter' })
}

test('an answer shows its sources, and a source opens the code', async () => {
  await openReport('Review', complete, { 'POST /chat': [201, answered('It calls `go` ⟦1⟧.')] })
  ask('How?')
  expect(await screen.findByText('Reading the code')).toBeTruthy()
  fireEvent.click(await screen.findByRole('button', { name: 'Source 1: open src/main.py, lines 3 to 4' }))
  await screen.findByRole('table')
  expect(markedLines()).toEqual([false, false, true, true])
  expect(selected()).toMatch(/^Review/) // the page being read stays
  expect(screen.getByRole('list', { name: 'Sources' }).textContent).toBe('Open 1. src/main.py:3-4')
})

test('questions wait until the code is searchable, and then show earlier ones', async () => {
  const answers = { '/chat': [200, [answered('An earlier answer.')]] }
  const { server } = await openReport('Summary', withStages({ ...complete, status: 'running' }, { index: 'running' }), answers)
  const box = screen.getByLabelText(QUESTION)
  expect([box.disabled, box.placeholder]).toEqual([true, 'Preparing the search'])
  await vi.waitFor(() => expect(server.stream.send).toBeTruthy())
  server.answers['/api/analyses/abc'] = [200, complete]
  act(() => server.stream.send(complete))
  expect(await screen.findByText('An earlier answer.')).toBeTruthy()
  expect([box.disabled, box.placeholder]).toEqual([false, 'Ask about the code'])
})

test('an example question is sent with one click', async () => {
  const { server } = await openReport('Summary', complete, { 'POST /chat': [201, answered('In main ⟦1⟧.')] })
  click('What problem does this project solve?')
  await screen.findByRole('button', { name: /^Source 1/ })
  expect(server.posted()).toEqual([['/api/analyses/abc/chat', { question: 'What problem does this project solve?' }]])
})

test('a hostile answer cannot add HTML, links or images', async () => {
  const hostile = 'Hi <img src=x onerror=alert(1)> <script>alert(1)</script> [click](https://evil.example) ![p](https://evil.example/p.png) ⟦1⟧ ⟦9⟧'
  await openReport('Summary', complete, { '/chat': [200, [answered(hostile)]] })
  await screen.findByRole('button', { name: /^Source 1/ })
  const chat = screen.getByRole('list', { name: 'Conversation' })
  expect(chat.querySelectorAll('img, a, script')).toHaveLength(0)
  expect(within(chat).queryByRole('button', { name: /^Source 9/ })).toBeNull()
  expect(chat.textContent).toContain('click')
})

test('when no model answers, the question can be sent again', async () => {
  await openReport('Summary', complete, { 'POST /chat': [503, { detail: 'No chat model can answer right now.' }] })
  ask('How does it work?')
  expect((await screen.findByRole('alert')).textContent).toBe('No chat model can answer right now.')
  expect(screen.getByLabelText(QUESTION).value).toBe('How does it work?')
})

test('an unanswered question has no sources', async () => {
  await openReport('Summary', complete, { '/chat': [200, [answered('The code does not show it.', { answered: false, citations: [] })]] })
  expect(await screen.findByText('The code does not show it.')).toBeTruthy()
  expect(screen.queryByRole('list', { name: 'Sources' })).toBeNull()
})

// --- small screens ---

test('on a phone the contents and the chat are drawers, and the chat keeps its text', async () => {
  useScreen(375)
  await openReport('Summary', complete, { '/chat': [200, [answered('It adds ⟦1⟧.')]] })
  expect(screen.queryByRole('navigation', { name: 'On this page' })).toBeNull()
  click('Contents')
  const drawer = within(screen.getByRole('dialog', { name: 'Contents' }))
  fireEvent.click(drawer.getByRole('button', { name: 'Main parts' }))
  expect(screen.queryByRole('dialog')).toBeNull() // it closes, because it covers what was asked for
  expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Main parts' }).closest('section'))

  click('Ask this repo')
  fireEvent.change(screen.getByLabelText(QUESTION), { target: { value: 'half a question' } })
  click('Close: Ask this repo')
  click('Ask this repo')
  expect(screen.getByLabelText(QUESTION).value).toBe('half a question')
  fireEvent.click(await screen.findByRole('button', { name: /^Source 1/ }))
  expect(screen.queryByRole('dialog')).toBeNull()
  await screen.findByRole('table')
  expect(markedLines()).toEqual([false, false, true, true])
})

test('on a tablet only the chat is a drawer', async () => {
  useScreen(1000)
  await openReport()
  expect(contents()).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Contents' })).toBeNull()
  click('Ask this repo')
  expect(screen.getByRole('dialog', { name: 'Ask this repo' })).toBeTruthy()
})

// --- the sample ---

test('the sample is a real report that needs no server, and its chat is off', async () => {
  const sample = { ...complete, stages: complete.stages.map(({ name }) => stage(name, 'done')) }
  const server = startServer({ '/sample/report.json': [200, sample], '/sample/files.json': [200, { 'src/main.py': source }] })
  delete server.answers['/api/health']
  delete server.answers['/api/account']
  open('/sample')
  expect(await screen.findByText('It adds numbers.')).toBeTruthy()
  expect(screen.getByText(/^Sample report: RepoLens read its own code on 2 January 2026/)).toBeTruthy()
  expect(screen.queryByLabelText(QUESTION)).toBeNull()
  expect(screen.getByText(/questions are switched off/)).toBeTruthy()
  click('Open src/main.py:3-4')
  await screen.findByRole('table')
  expect(markedLines()).toEqual([false, false, true, true])
  click('Close this file')
  fireEvent.click(screen.getAllByRole('button', { name: 'Open src/main.py' })[0])
  await screen.findByRole('table')
  const asked = fetch.mock.calls.map(([path]) => path).filter((path) => path !== '/api/account') // that one may fail
  expect(asked).toEqual(['/sample/report.json', '/sample/files.json']) // each only once
})

// --- accessibility ---

test('no part of the report has accessibility problems', async () => {
  await openReport('Summary', { ...complete, review: { ...complete.review, findings: [finding('R1', { path: 'src/main.py', start: 3, end: 4 })] } }, {
    '/chat': [200, [answered('It adds ⟦1⟧.')]],
  })
  await screen.findByRole('button', { name: /^Source 1/ })
  expect(await problems()).toEqual([])
  click('Open src/main.py:3-4')
  await screen.findByRole('table')
  expect(await problems()).toEqual([])
  cleanup()
  await openReport('Files')
  expect(await problems()).toEqual([])
  cleanup()
  useScreen(375)
  await openReport()
  click('Contents')
  expect(await problems()).toEqual([])
})

test('the line above the report is part of the page for screen readers', async () => {
  await openReport('Summary', { ...complete, status: 'partial' })
  expect(within(screen.getByRole('region', { name: 'About this report' })).getByText(/This result is partial/)).toBeTruthy()
  expect(await problems()).toEqual([])
})
