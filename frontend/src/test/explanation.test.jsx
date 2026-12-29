import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import ExplanationTab from '../report/ExplanationTab.jsx'
import FilesTab from '../report/FilesTab.jsx'
import ReviewTab from '../report/ReviewTab.jsx'
import SummaryTab from '../report/SummaryTab.jsx'
import { problems } from './accessibility.js'
import { finding, place, WithIndex } from './fakes.jsx'

const paragraph = (text, ...sources) => ({ text, sources: sources.length ? sources : [place('app/shop.py', 4, 9)] })
const explanation = {
  missing: [],
  topics: [
    {
      name: 'Orders', question: 'What happens to an order?', in_short: paragraph('It is priced and saved.'), files: ['app/shop.py', 'app/store.py'],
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
  render(
    <WithIndex>
      <ExplanationTab explanation={explanation} files={files} stage={stage('done')} running={false} open={null} onOpen={() => {}} {...props} />
    </WithIndex>,
  )
const index = () => within(screen.getByRole('navigation', { name: 'On this page' }))
const current = () => index().getAllByRole('button').filter((button) => button.getAttribute('aria-current')).map((button) => button.textContent)

// --- the text ---

test('every paragraph opens the lines it describes', () => {
  const onOpen = vi.fn()
  show({ onOpen })
  const part = within(screen.getByRole('heading', { name: 'How a price is made' }).closest('section'))
  fireEvent.click(part.getByRole('button', { name: 'Open app/shop.py:4-9' }))
  expect(onOpen).toHaveBeenCalledWith(place('app/shop.py', 4, 9))
  expect(screen.getByText(/it can still be wrong/)).toBeTruthy()
})

test('a chapter begins with its question and the short answer, if it has them', () => {
  const { container } = show()
  expect(screen.getByText('What happens to an order?')).toBeTruthy()
  expect(container.querySelector('.lead').textContent).toContain('It is priced and saved.')
  expect(container.querySelectorAll('.lead')).toHaveLength(1) // chapters of older analyses have none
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
  expect(screen.getByRole('status').textContent).toContain('one chapter after another')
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
  Element.prototype.scrollIntoView = function () { if (this.id) scrolled.push(this.id) } // the contents move along as well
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
  const page = container.querySelector('.page')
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
  const page = container.querySelector('.page')
  Element.prototype.scrollIntoView = () => { page.scrollTop = 900 }
  Object.defineProperty(page, 'scrollHeight', { value: 900 })
  fireEvent.click(index().getByRole('button', { name: 'Page' }))
  fireEvent.scroll(page)
  expect(current()).toEqual(['Page'])
  delete Element.prototype.scrollIntoView
})

const older = {
  overview: [paragraph('It sells.')], stack: [paragraph('Python')], setup: [],
  modules: [{ name: 'Tools', ...paragraph('The sums.') }], reading_order: [{ path: 'app/shop.py', reason: 'Start.' }],
}
const summary = {
  ...older, problem: [paragraph('Prices were wrong.')], problem_is_stated: false, limits: [paragraph('It works offline only.')],
  features: [{ name: 'Order a meal', ...paragraph('Choose and pay.') }], flow: [{ name: 'Open the list', ...paragraph('It shows meals.') }],
  ideas: [{ name: 'Fair prices', ...paragraph('One rule for all.') }],
}
const review = {
  findings: [finding('R1', { verified: true }), finding('R2'), finding('R3', { label: 'DESIGN NOTE' }), finding('R4', { label: 'REJECTED' })],
  reviewed: [], partly_reviewed: [], not_reviewed: [], scanners: [],
}

test.each([
  ['Explanation', <ExplanationTab explanation={explanation} files={files} onOpen={() => {}} />, 2],
  ['Summary', <SummaryTab summary={summary} onOpen={() => {}} />, 10],
  ['older Summary', <SummaryTab summary={older} onOpen={() => {}} />, 5],
  ['Files', <FilesTab files={[{ path: 'app/shop.py', file_id: 'F1' }]} counts={new Map()} />, 2],
  ['Review', <ReviewTab review={review} onOpen={() => {}} />, 5],
])('every entry of the %s index leads to its section', (_, page, sections) => {
  const reached = []
  Element.prototype.scrollIntoView = function () { if (this.id) reached.push(this.textContent) }
  render(<WithIndex>{page}</WithIndex>)
  const entries = () => index().getAllByRole('button').map((button) => button.textContent)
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

test('the summary says whether the repository names the problem itself', () => {
  const { rerender } = render(<SummaryTab summary={summary} onOpen={() => {}} />)
  expect(screen.getByText(/does not name this problem itself/)).toBeTruthy()
  rerender(<SummaryTab summary={{ ...summary, problem_is_stated: true }} onOpen={() => {}} />)
  expect(screen.queryByText(/does not name this problem itself/)).toBeNull()
})

test('the summary tells what and why before it tells how it is built', () => {
  render(<SummaryTab summary={summary} onOpen={() => {}} />)
  expect(screen.getAllByRole('heading', { level: 2 }).map((title) => title.textContent)).toEqual([
    'What it does', 'The problem it solves', 'What you can do with it', 'How it works', 'The ideas behind it', 'Good to know',
    'Main parts', 'Built with', 'Set it up', 'Where to start reading',
  ])
})

test.each([
  ['explanation', <ExplanationTab explanation={explanation} files={files} onOpen={() => {}} />],
  ['summary', <SummaryTab summary={summary} onOpen={() => {}} />],
])('the %s has no accessibility problems', async (_, page) => {
  render(<WithIndex>{page}</WithIndex>)
  expect(await problems({ wholePage: false })).toEqual([])
})
