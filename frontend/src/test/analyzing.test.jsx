import { act, fireEvent, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import { button, click, complete, open, source, startServer, summary, useScreen, waiting, withStages } from './fakes.jsx'

const reading = withStages(waiting, { download: 'running' })
const ranked = { ...withStages(waiting, { download: 'done', secrets: 'done', parse: 'done', map: 'done', notes: 'running' }), files: complete.files }

async function watch(analysis, answers = {}) {
  const server = startServer({ '/api/analyses/abc': [200, analysis], '/files/src/main.py': [200, source], ...answers })
  open('/analyzing/abc')
  await screen.findByText('someone/project')
  if (analysis.status === 'running') await vi.waitFor(() => expect(server.stream.send).toBeTruthy())
  return server
}
const step = (name) => within(screen.getByRole('list', { name: 'Steps' })).getByText(name).closest('li')
const send = (server, analysis) => {
  server.answers['/api/analyses/abc'] = [200, analysis]
  act(() => server.stream.send(analysis))
}
const frontCard = () => screen.getByRole('article')

test('shows what is being done, and the names of real files as they arrive', async () => {
  const server = await watch(reading)
  expect(step('Read the code').textContent).toContain('Downloading the repository')
  expect(step('Write the summary').textContent).toContain('waiting')
  expect(frontCard().textContent).toContain('Waiting for the files')
  await vi.waitFor(() => expect(document.title).toBe('Analyzing someone/project - RepoLens')) // set just after the first drawing
  send(server, ranked)
  await vi.waitFor(() => expect(within(frontCard()).getByRole('heading').textContent).toBe('src/core/tools.py')) // the first by rank
  expect(document.body.textContent).not.toContain('logo.png') // it was skipped, so there is nothing to show
})

test('the front card shows the code and then makes room for the next file', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'], shouldAdvanceTime: true })
  await watch({ ...ranked, files: [complete.files[1], complete.files[0]] })
  await vi.waitFor(() => expect(frontCard().textContent).toContain('def go():'))
  expect(frontCard().textContent).toContain('1 function or class, number 1 of 2 by importance')
  for (const phase of [2300, 1700, 850]) await act(() => vi.advanceTimersByTimeAsync(phase + 50)) // scan, result, leave
  expect(within(frontCard()).getByRole('heading').textContent).toBe('src/core/tools.py')
})

test('the cards can be paused', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'], shouldAdvanceTime: true })
  await watch(ranked)
  await act(() => vi.advanceTimersByTimeAsync(100))
  click('Pause')
  const name = frontCard().textContent
  await act(() => vi.advanceTimersByTimeAsync(20000))
  expect(frontCard().textContent).toBe(name)
  expect(button('Go on')).toBeTruthy()
})

test('without motion there is no moving line, and the facts are shown at once', async () => {
  useScreen(1440, { still: true })
  await watch({ ...ranked, files: [complete.files[1]] })
  await vi.waitFor(() => expect(frontCard().textContent).toContain('def go():'))
  expect(document.querySelector('.card-scan')).toBeNull()
  expect(frontCard().querySelector('.card-facts-shown')).toBeTruthy()
})

test('the explanation is ready first and can be read at once', async () => {
  const server = await watch(ranked)
  expect(button('Read the explanation').disabled).toBe(true)
  const section = { heading: 'The sum', paragraphs: [{ text: 'It adds one by one.', sources: [] }] }
  const explanation = { topics: [{ name: 'Adding', question: 'How?', in_short: null, files: [], sections: [section] }], missing: [] }
  send(server, { ...withStages(ranked, { notes: 'done', explanation: 'done', summary: 'running' }), explanation })
  await vi.waitFor(() => expect(button('Read the explanation').disabled).toBe(false))
  click('Read the explanation')
  expect(await screen.findByText('It adds one by one.')).toBeTruthy()
})

test('the summary can be read as soon as it is ready, and then the report does not jump', async () => {
  const server = await watch(ranked)
  const withSummary = { ...withStages(ranked, { notes: 'done', explanation: 'done', summary: 'done', review: 'running' }), summary }
  send(server, withSummary)
  await vi.waitFor(() => expect(button('Read the summary')).toBeTruthy())
  click('Read the summary')
  expect(await screen.findByText('It adds numbers.')).toBeTruthy()
  await vi.waitFor(() => expect(server.stream.send).toBeTruthy())
  expect(screen.getByText(/Still working/).textContent).toContain('check the findings')
  fireEvent.click(screen.getByRole('tab', { name: 'Explanation' }))
  send(server, complete)
  expect(await screen.findByText('The full report is ready.')).toBeTruthy()
  expect(screen.getByRole('tab', { name: 'Explanation' }).getAttribute('aria-selected')).toBe('true')
})

test('the report opens by itself when the analysis finishes', async () => {
  const server = await watch(ranked)
  const { stream } = server // the report opens another one
  send(server, complete)
  expect(await screen.findByText('It adds numbers.')).toBeTruthy()
  expect(window.location.pathname).toBe('/report/abc')
  expect(stream.close).toHaveBeenCalled()
})

test('cancelling asks once more, and then says what happened', async () => {
  const server = await watch(ranked, { 'POST /cancel': [200, { status: 'running' }] })
  click('Cancel analysis')
  expect(server.posted()).toEqual([])
  click('Keep going')
  click('Cancel analysis')
  await act(async () => click('Yes, cancel it'))
  expect(server.posted()).toEqual([['/api/analyses/abc/cancel', {}]])
  send(server, { ...ranked, status: 'cancelled', error: 'You cancelled this analysis.' })
  expect(await screen.findByRole('heading', { name: 'The analysis was cancelled' })).toBeTruthy()
  expect(screen.getByRole('alert').textContent).toContain('You cancelled this analysis.')
  expect(screen.queryByRole('button', { name: 'Cancel analysis' })).toBeNull()
})

test('a failure says what went wrong and can be tried again', async () => {
  const server = await watch({ ...withStages(waiting, { download: ['failed', 'Too big.'] }), status: 'failed', error: 'Too big.' })
  expect(screen.getByRole('heading', { name: 'The analysis failed' })).toBeTruthy()
  expect(screen.getByRole('alert').textContent).toContain('Too big.')
  server.answers['POST /api/analyses'] = [201, { id: 'new', reused: false }]
  server.answers['/api/analyses/new'] = [200, { ...reading, id: 'new' }]
  click('Start it again')
  expect(await screen.findByRole('heading', { name: 'Going through your files' })).toBeTruthy()
  expect(window.location.pathname).toBe('/analyzing/new')
  expect(server.posted()).toEqual([['/api/analyses', { url: 'https://github.com/someone/project' }]])
})

test('says why a queued analysis has not started', async () => {
  await watch({ ...waiting, status: 'queued' })
  expect(screen.getByText(/Waiting for another analysis to finish/)).toBeTruthy()
})

test('says when the connection is lost, until it is back', async () => {
  const server = await watch(reading)
  act(() => server.stream.fail())
  expect(screen.getByRole('alert').textContent).toContain('connection to the RepoLens server was lost')
  act(() => server.stream.send(reading))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('an unknown analysis says so', async () => {
  startServer({ '/api/analyses/abc': [404, { detail: 'This analysis does not exist.' }] })
  open('/analyzing/abc')
  expect((await screen.findByRole('alert')).textContent).toBe('This analysis does not exist.')
})

test('the analyzing page has no accessibility problems', async () => {
  const server = await watch(ranked)
  expect(await problems()).toEqual([])
  click('Cancel analysis')
  expect(await problems()).toEqual([])
  send(server, { ...ranked, status: 'failed', error: 'Too big.' })
  await screen.findByRole('alert')
  expect(await problems()).toEqual([])
})
