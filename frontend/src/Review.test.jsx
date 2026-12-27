import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import Review from './components/Review.jsx'

const finding = (id, extra = {}) => ({
  id, label: 'LIKELY', verified: false, path: 'app/tools.py', start: 7, end: 8, quote: 'def half(x):\n    return x / 0',
  kind: 'bug', severity: 'high', title: `Problem ${id}`, explanation: 'It always fails.', suggestion: 'Divide by 2.',
  sources: [{ by: 'Model review', title: `Problem ${id}` }], model: 'kimi', ...extra,
})
const review = (extra = {}) => ({
  findings: [finding('R1')], reviewed: ['app/tools.py'], partly_reviewed: [], not_reviewed: [],
  scanners: [
    { name: 'Gitleaks', status: 'skipped', detail: 'it is not installed' },
    { name: 'Ruff', status: 'done', detail: '1 reports from 3 files' },
    { name: 'Bandit', status: 'failed', detail: 'it stopped after 120 seconds' },
  ],
  ...extra,
})
const stage = (status, detail = '', name = 'review') => ({ name, status, detail })
const checkStage = (status, detail) => stage(status, detail, 'verify')
const check = (verdict, extra = {}) => ({
  verdict, reason: 'With 0 it divides by zero.', evidence: [{ path: 'app/tools.py', line: 8, quote: '' }, { path: 'app/main.py', line: 3, quote: '' }],
  trigger: 'x = 0', control: 'x = 1', model: 'hydrogen', ...extra,
})
const section = (name) => within(screen.getByRole('heading', { name }).closest('section'))
const show = (props) => render(<Review review={review()} stage={stage('done')} checkStage={checkStage('done')} running={false} open={null} onOpen={() => {}} {...props} />)
afterEach(cleanup)

test('a finding shows its lines, says that it is not verified, and opens the code', () => {
  const onOpen = vi.fn()
  show({ onOpen })
  expect(screen.getByText(/come from reading the code, not from running it/)).toBeTruthy()
  expect(section('Not verified (1)').getByText('Problem R1')).toBeTruthy()
  const item = screen.getByRole('heading', { name: 'Problem R1' }).closest('li')
  expect(within(item).getByText('High')).toBeTruthy()
  expect(within(item).getByLabelText('The code this is about').textContent).toBe('7def half(x):8    return x / 0')
  fireEvent.click(within(item).getByRole('button'))
  expect(onOpen).toHaveBeenCalledWith({ path: 'app/tools.py', start: 7, end: 8 })
})

test('shared indentation is not shown, but the shape of the code stays', () => {
  show({ review: review({ findings: [finding('R1', { quote: '        if a:\n\n            b()', end: 9 })] }) })
  expect(screen.getByLabelText('The code this is about').textContent).toBe('7if a:89    b()')
})

test('a checked finding shows the second opinion without calling it a proof', () => {
  const onOpen = vi.fn()
  show({ onOpen, review: review({ findings: [finding('R1', { verified: true, check: check('holds') }), finding('R2')] }) })
  const likely = section('Likely problems (1)')
  expect(likely.getByText(/tried to disprove these and could not. Both can still be wrong/)).toBeTruthy()
  expect(likely.getByRole('heading', { name: 'A second model could not disprove this' })).toBeTruthy()
  expect(likely.getByText('Should go wrong:').parentElement.textContent).toBe('Should go wrong: x = 0')
  expect(likely.getByText('Should work:').parentElement.textContent).toBe('Should work: x = 1')
  expect(likely.getByText(/not by running the code. Checked by hydrogen/)).toBeTruthy()
  expect(section('Not verified (1)').getByText('Problem R2')).toBeTruthy()
  expect(likely.queryByRole('button', { name: 'Open app/tools.py:8' })).toBeNull() // already in the quote above
  fireEvent.click(likely.getByRole('button', { name: 'Open app/main.py:3' }))
  expect(onOpen).toHaveBeenCalledWith({ path: 'app/main.py', start: 3, end: 3 })
  expect(document.body.textContent).not.toMatch(/confirmed problem|proven/i)
})

test('rejected findings are hidden at first and keep their reason', () => {
  show({ review: review({ findings: [finding('R1', { label: 'REJECTED', check: check('wrong') })] }) })
  expect(screen.queryByRole('heading', { name: /Likely problems|Not verified/ })).toBeNull()
  expect(screen.getByText('No problem is left.')).toBeTruthy()
  const rejected = section('Rejected (1)')
  expect(rejected.getByText('Problem R1').closest('details').open).toBe(false)
  expect(rejected.getByText('Why it was rejected')).toBeTruthy()
  expect(rejected.getByText('With 0 it divides by zero.')).toBeTruthy()
  expect(rejected.queryByText('Should go wrong:')).toBeNull()
  expect(rejected.queryByText('Possible fix:')).toBeNull() // there is nothing to fix
})

test('undecided and unchecked findings say why they are not verified', () => {
  const none = check('not checked', { reason: 'no other model answered', evidence: [] })
  show({ review: review({ findings: [finding('R1', { check: check('unsure') }), finding('R2', { check: none })] }) })
  const list = section('Not verified (2)')
  expect(list.getByRole('heading', { name: 'A second model could not decide' })).toBeTruthy()
  expect(list.getByText('Not checked by a second model: no other model answered.')).toBeTruthy()
})

test('says when the second check is running, partial or failed', () => {
  show({ checkStage: checkStage('running'), running: true })
  expect(screen.getByRole('status').textContent).toContain('trying to disprove each finding')
  cleanup()
  show({ checkStage: checkStage('partial', 'The limit was reached') })
  expect(screen.getByRole('status').textContent).toBe('Some findings could not be checked by a second model.The limit was reached')
  cleanup()
  show({ checkStage: checkStage('failed', 'No model could answer') })
  expect(screen.getByRole('status').textContent).toContain('No second model could check the findings.')
})

test('design notes are apart from problems', () => {
  show({ review: review({ findings: [finding('R1'), finding('R2', { label: 'DESIGN NOTE', kind: 'design', severity: 'low' })] }) })
  expect(section('Not verified (1)').queryByText('Problem R2')).toBeNull()
  expect(section('Design notes (1)').getByText('Problem R2')).toBeTruthy()
})

test('every source of a joined finding is named', () => {
  const sources = [{ by: 'Model review', title: 'Problem R1' }, { by: 'Bandit B608', title: 'Possible SQL injection' }]
  show({ review: review({ findings: [finding('R1', { sources })] }) })
  expect(screen.getByText(/Reported by Model review/).textContent).toBe('Reported by Model review, also by Bandit B608 ("Possible SQL injection")')
})

test('scanners that did not run and files that were not read are named', () => {
  show({ review: review({ not_reviewed: ['app/big.py', 'app/last.py'] }) })
  expect(screen.getByText('Not run: it is not installed')).toBeTruthy()
  expect(screen.getByText('Failed: it stopped after 120 seconds')).toBeTruthy()
  expect(screen.getByText('Not read by the model: 2 files')).toBeTruthy()
  expect(screen.getByRole('button', { name: /app\/big\.py/, hidden: true })).toBeTruthy()
})

test('no findings is not presented as proof', () => {
  show({ review: review({ findings: [] }) })
  expect(screen.getByText(/does not prove that there are none/)).toBeTruthy()
})

test('says when only the scanners are done, and when the model failed', () => {
  show({ stage: stage('running'), running: true })
  expect(screen.getByRole('status').textContent).toContain('still reading the main files')
  cleanup()
  show({ stage: stage('failed', 'No model could answer'), review: review({ findings: [] }) })
  expect(screen.getByRole('status').textContent).toContain('only the reports of the scanners')
  expect(screen.getByRole('status').textContent).toContain('No model could answer')
  expect(screen.queryByText(/No problems were reported/)).toBeNull()
})

test('waiting and failed reviews have their own messages', () => {
  show({ review: null, stage: stage('waiting'), running: true })
  expect(screen.getByRole('status').textContent).toContain('The review starts when')
  cleanup()
  show({ review: null, stage: stage('failed', 'Something went wrong') })
  expect(screen.getByText('The code could not be reviewed.')).toBeTruthy()
  expect(screen.getByText('Something went wrong')).toBeTruthy()
})

test('text from the repository and the model stays text', () => {
  const evil = '<img src=x onerror=alert(1)>'
  const { container } = show({ review: review({ findings: [finding('R1', { title: evil, explanation: evil, quote: evil, end: 7 })] }) })
  expect(container.querySelector('img')).toBeNull()
  expect(screen.getByRole('heading', { name: evil })).toBeTruthy()
})

test('the review has no accessibility problems', async () => {
  show({ review: review({ findings: [finding('R1', { verified: true, check: check('holds') }), finding('R2'), finding('R3', { label: 'REJECTED', check: check('wrong') })] }) })
  expect(await problems()).toEqual([])
})
