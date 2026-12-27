import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import Explanation from './components/Explanation.jsx'
import Overview from './components/Overview.jsx'
import Review from './components/Review.jsx'

const place = (path, start = null, end = null) => ({ path, start, end })
const paragraph = (text, ...sources) => ({ text, sources: sources.length ? sources : [place('app/shop.py', 4, 9)] })
const explanation = {
  missing: [],
  topics: [
    {
      name: 'Orders', files: ['app/shop.py', 'app/store.py'],
      sections: [
        { heading: 'What it is for', paragraphs: [paragraph('It sells things.')] },
        { heading: 'How a price is made', paragraphs: [paragraph('`price_order` adds up, then save_order() runs with 2 * 3 * 4.')] },
      ],
    },
    { name: 'Page', files: ['web/page.js'], sections: [{ heading: 'What it shows', paragraphs: [paragraph('A list.', place('web/page.js', 1, 2))] }] },
  ],
}
const files = [{ path: 'app/shop.py', note: 'Prices orders.' }, { path: 'web/page.js', note: null }]
const stage = (status, detail = '') => ({ name: 'explanation', status, detail })
const show = (props) =>
  render(<Explanation explanation={explanation} files={files} stage={stage('done')} running={false} open={null} onOpen={() => {}} {...props} />)
const index = () => within(screen.getByRole('navigation', { name: 'On this page' }))
const current = () => index().getAllByRole('button').filter((button) => button.getAttribute('aria-current')).map((button) => button.textContent)
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

// --- the text ---

test('every paragraph opens the lines it describes', () => {
  const onOpen = vi.fn()
  show({ onOpen })
  const part = within(screen.getByRole('heading', { name: 'How a price is made' }).closest('section'))
  fireEvent.click(part.getByRole('button', { name: 'Open app/shop.py:4-9' }))
  expect(onOpen).toHaveBeenCalledWith(place('app/shop.py', 4, 9))
  expect(screen.getByText(/it can still be wrong/)).toBeTruthy()
})

test('code names look like code, and the rest of the text is not changed', () => {
  show()
  const text = screen.getByText(/adds up, then/)
  expect(text.textContent).toBe('price_order adds up, then save_order() runs with 2 * 3 * 4.')
  expect([...text.querySelectorAll('code')].map((code) => code.textContent)).toEqual(['price_order', 'save_order()'])
})

test('a hostile text cannot add HTML, links or images', () => {
  const hostile = '<img src=x onerror=alert(1)> [click](https://evil.example) ![p](https://evil.example/p.png) `<script>alert(1)</script>`'
  const topic = { name: '<b>x</b>', files: [], sections: [{ heading: '<i>y</i>', paragraphs: [paragraph(hostile)] }] }
  const { container } = show({ explanation: { topics: [topic], missing: [] } })
  expect(container.querySelectorAll('img, a, script, b, i')).toHaveLength(0)
  expect(container.textContent).toContain('[click](https://evil.example)')
})

test('the files of a part are listed with their notes', () => {
  show()
  const list = within(screen.getByText('Based on 2 files, 1 of them described').closest('details'))
  expect(list.getByRole('button', { name: 'Open app/store.py' })).toBeTruthy()
  expect(list.getByText('Prices orders.')).toBeTruthy()
  expect(list.getByText('Not described in the text.').previousSibling.textContent).toContain('store.py')
  expect(screen.getByText('Based on 1 file')).toBeTruthy()
})

test('it says what is missing, what it waits for, and why it failed', () => {
  show({ explanation: { ...explanation, missing: ['Search'] }, stage: stage('partial', 'No model could answer.') })
  expect(screen.getByRole('status').textContent).toBe('Not explained: Search. No model could answer.')
  cleanup()
  show({ explanation: null, stage: stage('waiting'), running: true })
  expect(screen.getByRole('status').textContent).toContain('written after the overview and the diagram')
  cleanup()
  show({ explanation: null, stage: stage('failed', 'No model could answer.'), running: true })
  expect(screen.getByText('The detailed explanation could not be written.')).toBeTruthy()
  expect(screen.getByText('No model could answer.')).toBeTruthy()
  cleanup()
  show({ explanation: null, stage: stage('done', 'No code files were found.') })
  expect(screen.getByText('There is no code to explain in this repository.')).toBeTruthy()
})

// --- the index ---

test('a click in the index goes to the section and marks it', () => {
  const scrolled = []
  Element.prototype.scrollIntoView = function () { scrolled.push(this.id) }
  show()
  expect(current()).toEqual(['Orders'])
  fireEvent.click(index().getByRole('button', { name: 'How a price is made' }))
  const target = screen.getByRole('heading', { name: 'How a price is made' }).closest('section')
  expect(scrolled).toEqual([target.id])
  expect(document.activeElement).toBe(target)
  expect(current()).toEqual(['How a price is made'])
  delete Element.prototype.scrollIntoView
})

test('only the parts of the section being read are listed', () => {
  show()
  expect(index().queryByRole('button', { name: 'What it shows' })).toBeNull()
  fireEvent.click(index().getByRole('button', { name: 'Page' }))
  expect(index().getByRole('button', { name: 'What it shows' })).toBeTruthy()
  expect(index().queryByRole('button', { name: 'What it is for' })).toBeNull()
})

test('scrolling marks the section being read', () => {
  const { container } = show()
  const page = container.firstChild
  const tops = { 'explain-1': -500, 'explain-1-1': -450, 'explain-1-2': 60, 'explain-2': 700, 'explain-2-1': 760 }
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function () {
    return { top: tops[this.id] ?? 0, bottom: 600 }
  })
  Object.defineProperty(page, 'scrollHeight', { value: 3000 })
  page.scrollTop = 500
  fireEvent.scroll(page)
  expect(current()).toEqual(['How a price is made'])
  page.scrollTop = 2400 // the end: the last section may never reach the top
  fireEvent.scroll(page)
  expect(current()).toEqual(['What it shows'])
})

test('the scroll that a click causes does not mark another section', () => {
  const { container } = show()
  const page = container.firstChild
  Element.prototype.scrollIntoView = () => { page.scrollTop = 900 }
  Object.defineProperty(page, 'scrollHeight', { value: 900 })
  fireEvent.click(index().getByRole('button', { name: 'Page' }))
  fireEvent.scroll(page)
  expect(current()).toEqual(['Page'])
  delete Element.prototype.scrollIntoView
})

test('on a small screen the index is a menu that closes after a choice', () => {
  show()
  const menu = index().getByRole('button', { name: /^Contents/ })
  expect(menu.getAttribute('aria-expanded')).toBe('false')
  fireEvent.click(menu)
  expect(menu.getAttribute('aria-expanded')).toBe('true')
  fireEvent.click(index().getByRole('button', { name: 'Page' }))
  expect(menu.getAttribute('aria-expanded')).toBe('false')
  expect(menu.textContent).toContain('Page')
})

const summary = {
  overview: [paragraph('It sells.')], stack: [paragraph('Python')], setup: [],
  modules: [{ name: 'Tools', ...paragraph('The sums.') }], reading_order: [{ path: 'app/shop.py', reason: 'Start.' }],
}
const finding = (id, extra) => ({
  id, label: 'LIKELY', verified: false, path: 'app/shop.py', start: 1, end: 1, quote: 'x', kind: 'bug', severity: 'high',
  title: `Problem ${id}`, explanation: 'Bad.', suggestion: '', sources: [{ by: 'Model review', title: `Problem ${id}` }], model: 'kimi', ...extra,
})
const review = {
  findings: [finding('R1', { verified: true }), finding('R2'), finding('R3', { label: 'DESIGN NOTE' }), finding('R4', { label: 'REJECTED' })],
  reviewed: [], partly_reviewed: [], not_reviewed: [], scanners: [],
}

test.each([
  ['Explanation', <Explanation explanation={explanation} files={files} onOpen={() => {}} />, 2],
  ['Overview', <Overview summary={summary} onOpen={() => {}} />, 5],
  ['Review', <Review review={review} onOpen={() => {}} />, 5],
])('every entry of the %s index leads to its section', (_, page, sections) => {
  const reached = []
  Element.prototype.scrollIntoView = function () { reached.push(this.textContent) }
  render(page)
  const entries = () => index().getAllByRole('button').slice(1).map((button) => button.textContent)
  const seen = new Set()
  for (let left = entries(); left.length; left = entries().filter((title) => !seen.has(title))) {
    seen.add(left[0])
    fireEvent.click(index().getByRole('button', { name: left[0] }))
    expect(reached.at(-1)).toContain(left[0] === 'What it does' ? 'It sells.' : left[0])
  }
  expect(document.querySelectorAll('section[id]:not(section section)')).toHaveLength(sections)
  expect(seen.size).toBeGreaterThanOrEqual(sections)
  delete Element.prototype.scrollIntoView
})

test('the explanation has no accessibility problems', async () => {
  show()
  expect(await problems()).toEqual([])
})
