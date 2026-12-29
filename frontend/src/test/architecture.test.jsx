import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { readFileSync } from 'node:fs'
import { expect, test, vi } from 'vitest'
import ArchitectureTab from '../report/ArchitectureTab.jsx'
import { draw } from '../report/Diagram.jsx'
import { problems } from './accessibility.js'
import { button, click, place } from './fakes.jsx'

const evidence = (extra) => ({ src: 'app/main.py', dst: 'app/orders.py', kind: 'call', line: 9, dst_symbol: 'load', detail: '', ...extra })
const diagram = {
  mermaid: [
    'flowchart TB', '  subgraph G1["Core"]', '    F1["Start<br/>app/main.py"]', '    F2["Orders<br/>app/orders.py"]', '    F3["Store<br/>app/store.py"]', '  end',
    '  F1 -->|"loads orders"| F2', '  F2 -.->|"reads"| F3', '',
  ].join('\n'),
  nodes: [
    { id: 'F1', path: 'app/main.py', label: 'Start', group: 'Core' },
    { id: 'F2', path: 'app/orders.py', label: 'Orders', group: 'Core' },
    { id: 'F3', path: 'app/store.py', label: 'Store', group: 'Core' },
  ],
  arrows: [
    { source: 'F1', target: 'F2', label: 'loads orders', exact: true, evidence: [evidence(), evidence({ kind: 'import', line: 1 })] },
    { source: 'F2', target: 'F3', label: 'reads', exact: false, evidence: [evidence({ src: 'app/orders.py', line: 20, dst_symbol: 'Store.fetch' })] },
  ],
}
const show = (props = {}) => {
  const [onOpen, onShowFindings] = [vi.fn(), vi.fn()]
  const view = render(
    <ArchitectureTab diagram={diagram} counts={new Map()} stage={{ status: 'done' }} running={false} open={null} onOpen={onOpen} onShowFindings={onShowFindings} {...props} />,
  )
  return { onOpen, onShowFindings, ...view }
}
const section = (name) => within(screen.getByRole('heading', { name }).closest('section'))
const part = (container, id) =>
  waitFor(() => {
    const element = container.querySelector(`.diagram-paper:not([hidden]) :is(.node, .edgeLabel)[data-id="${id}"]`)
    expect(element).toBeTruthy()
    return element
  }, { timeout: 5000 })
const tagsIn = (content) => [...new Set([...content.querySelectorAll('*')].map((element) => element.tagName.toLowerCase()))].sort()

test('hostile labels are drawn as plain text', async () => {
  // The backend tests check that the compiler writes exactly this file.
  const { content } = await draw(readFileSync('../backend/tests/samples/hostile.mmd', 'utf8'))
  expect(tagsIn(content)).toEqual(['g', 'path', 'rect', 'svg', 'text', 'tspan'])
  const attributes = [...content.querySelectorAll('*')].flatMap((element) => [...element.attributes])
  expect(attributes.filter(({ name, value }) => /^on|href/.test(name) || /javascript:|url\(/.test(value))).toEqual([])
  expect(content.querySelectorAll('.node')).toHaveLength(5) // the labels added no box
  expect(content.querySelectorAll('.cluster')).toHaveLength(2)
  expect(content.querySelectorAll('.edge')).toHaveLength(2) // and no arrow
  expect(content.textContent).toContain('<script>alert(1)')
})

test('a drawing is cleaned even if Mermaid lets something through', async () => {
  const bad = `<svg onload="alert(1)"><script>alert(1)</script><style>*{}</style><image href="https://x.example/a.png"/>
    <a href="javascript:alert(1)"><text>Start</text></a><foreignObject><img src="x" onerror="alert(1)"></foreignObject><rect width="5"/></svg>`
  vi.resetModules()
  vi.doMock('mermaid', () => ({ default: { initialize: () => {}, render: async () => ({ svg: bad, width: 10 }) } }))
  const { draw: drawBad } = await import('../report/Diagram.jsx')
  const { content } = await drawBad('flowchart TB')
  vi.doUnmock('mermaid')
  expect(content.querySelector('rect').getAttribute('width')).toBe('5')
  expect(tagsIn(content).filter((tag) => !['svg', 'text', 'rect'].includes(tag))).toEqual([])
  expect([...content.querySelectorAll('*')].flatMap((element) => element.getAttributeNames())).toEqual(['width'])
})

test('boxes open files, and arrows open the line that proves them', async () => {
  const { container, onOpen } = show()
  fireEvent.click((await part(container, 'F2')).querySelector('rect'))
  expect(onOpen).toHaveBeenLastCalledWith(place('app/orders.py'))
  fireEvent.click((await part(container, 'L_F1_F2_0')).querySelector('text'))
  expect(onOpen).toHaveBeenLastCalledWith(place('app/main.py', 9))
})

test('parts with findings are marked, explained in the legend and listed', async () => {
  const { container, onShowFindings } = show({ counts: new Map([['app/orders.py', 2], ['not/drawn.py', 1]]) })
  expect((await part(container, 'F2')).hasAttribute('data-affected')).toBe(true)
  expect((await part(container, 'F1')).hasAttribute('data-affected')).toBe(false)
  expect(screen.getByText('Has findings')).toBeTruthy()
  const list = section('Parts with findings')
  expect(list.getAllByRole('listitem')).toHaveLength(1)
  fireEvent.click(list.getByRole('button', { name: 'Show 2 findings' }))
  expect(onShowFindings).toHaveBeenCalledWith('app/orders.py')
  cleanup()
  show()
  expect(screen.queryByText('Has findings')).toBeNull()
})

test('uncertain arrows are dashed and say so in the list', async () => {
  const { container } = show()
  await part(container, 'F1')
  const style = (id) => container.querySelector(`.edge[data-id="${id}"]`).getAttribute('class')
  expect(style('L_F1_F2_0')).toContain('edge-pattern-solid')
  expect(style('L_F2_F3_0')).toContain('edge-pattern-dotted')
  const rows = section('Connections').getAllByRole('listitem')
  expect(rows[0].textContent).not.toContain('matched by name')
  expect(rows.find((row) => row.textContent.includes('reads')).textContent).toContain('Likely, matched by name only')
})

test('the code on show is marked in the diagram and in the list', async () => {
  const { container } = show({ open: place('app/main.py', 9) })
  expect((await part(container, 'L_F1_F2_0')).hasAttribute('data-open')).toBe(true)
  expect((await part(container, 'L_F2_F3_0')).hasAttribute('data-open')).toBe(false)
  expect(button('Open app/main.py:9').getAttribute('aria-pressed')).toBe('true')
})

test('the list still works when the picture cannot be drawn', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  const { onOpen } = show({ diagram: { ...diagram, mermaid: 'flowchart TB\n  F1 --' } })
  expect((await screen.findByRole('alert')).textContent).toContain('could not draw')
  click('Open app/orders.py:20')
  expect(onOpen).toHaveBeenCalledWith(place('app/orders.py', 20))
})

test('the diagram can be zoomed', async () => {
  const { container } = show()
  await part(container, 'F1')
  const width = () => parseFloat(container.querySelector('.diagram-paper').style.width)
  const before = width()
  click('Zoom in')
  expect(width()).toBeGreaterThan(before)
  click('Zoom out')
  expect(width()).toBeCloseTo(before)
  Object.defineProperty(screen.getByRole('group', { name: /^Diagram/ }), 'clientWidth', { value: 200 })
  click('Fit to width')
  expect(width()).toBeCloseTo(200)
})

test('says why there is no diagram', () => {
  show({ diagram: null, running: true, stage: { status: 'running' } })
  expect(screen.getByRole('status').textContent).toContain('Choosing the main parts')
  cleanup()
  show({ diagram: null, stage: { status: 'failed', detail: 'No model answered.' } })
  expect(screen.getByText('The diagram could not be made.')).toBeTruthy()
  expect(screen.getByText('No model answered.')).toBeTruthy()
  cleanup()
  show({ diagram: null, stage: { status: 'done', detail: 'No links between code files were found' } })
  expect(screen.getByText('There is no diagram for this repository.')).toBeTruthy()
})

test('the architecture has no accessibility problems', async () => {
  const { container } = show({ counts: new Map([['app/orders.py', 2]]) })
  await part(container, 'F1')
  expect(await problems({ wholePage: false })).toEqual([])
})
