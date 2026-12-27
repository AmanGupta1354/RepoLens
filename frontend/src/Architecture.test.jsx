import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { readFileSync } from 'node:fs'
import { afterEach, expect, test, vi } from 'vitest'
import { problems } from './accessibility.js'
import Architecture from './components/Architecture.jsx'
import { draw } from './components/Diagram.jsx'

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
  const onOpen = vi.fn()
  const view = render(<Architecture diagram={diagram} stage={{ status: 'done' }} running={false} open={null} onOpen={onOpen} {...props} />)
  return { onOpen, ...view }
}
const part = (container, id) => waitFor(() => {
  const element = container.querySelector(`.node[data-id="${id}"], .edgeLabel[data-id="${id}"]`)
  expect(element).toBeTruthy()
  return element
}, { timeout: 5000 })

afterEach(cleanup)

test('hostile labels are drawn as plain text', async () => {
  // The backend tests check that the compiler writes exactly this file.
  const { svg } = await draw(readFileSync('../backend/tests/samples/hostile.mmd', 'utf8'))
  const box = document.createElement('div')
  box.innerHTML = svg
  const tags = new Set([...box.querySelectorAll('*')].map((element) => element.tagName.toLowerCase()))
  expect([...tags].sort()).toEqual(['g', 'path', 'rect', 'svg', 'text', 'tspan'])
  const attributes = [...box.querySelectorAll('*')].flatMap((element) => [...element.attributes])
  expect(attributes.filter(({ name, value }) => /^on|href/.test(name) || /javascript:|url\(/.test(value))).toEqual([])
  expect(box.querySelectorAll('.node')).toHaveLength(5) // the labels added no box
  expect(box.querySelectorAll('.cluster')).toHaveLength(2)
  expect(box.querySelectorAll('.edge')).toHaveLength(2) // and no arrow
  expect(box.textContent).toContain('<script>alert(1)')
})

test('a drawing is cleaned even if Mermaid lets something through', async () => {
  const bad = `<svg onload="alert(1)"><script>alert(1)</script><style>*{}</style><image href="https://x.example/a.png"/>
    <a href="javascript:alert(1)"><text>Start</text></a><foreignObject><img src="x" onerror="alert(1)"></foreignObject><rect width="5"/></svg>`
  vi.resetModules()
  vi.doMock('mermaid', () => ({ default: { initialize: () => {}, render: async () => ({ svg: bad, width: 10 }) } }))
  const { draw: drawBad } = await import('./components/Diagram.jsx')
  const { svg } = await drawBad('flowchart TB')
  vi.doUnmock('mermaid')
  expect(svg).toContain('<rect width="5"')
  expect(svg).not.toMatch(/script|onload|onerror|style|<a|href|image|foreignObject|<img/i)
})

test('boxes open files, and arrows open the line that proves them', async () => {
  const { container, onOpen } = show()
  fireEvent.click((await part(container, 'F2')).querySelector('rect'))
  expect(onOpen).toHaveBeenLastCalledWith({ path: 'app/orders.py', start: null, end: null })
  fireEvent.click((await part(container, 'L_F1_F2_0')).querySelector('text'))
  expect(onOpen).toHaveBeenLastCalledWith({ path: 'app/main.py', start: 9, end: 9 })
})

test('uncertain arrows are dashed and say so in the list', async () => {
  const { container } = show()
  await part(container, 'F1')
  const style = (id) => container.querySelector(`.edge[data-id="${id}"]`).getAttribute('class')
  expect(style('L_F1_F2_0')).toContain('edge-pattern-solid')
  expect(style('L_F2_F3_0')).toContain('edge-pattern-dotted')
  const rows = within(screen.getByRole('region', { hidden: true, name: /Connections/ })).getAllByRole('listitem')
  expect(rows[0].textContent).not.toContain('matched by name')
  expect(rows.find((row) => row.textContent.includes('reads')).textContent).toContain('Likely, matched by name only')
})

test('the code on show is marked in the diagram and in the list', async () => {
  const { container } = show({ open: { path: 'app/main.py', start: 9, end: 9 } })
  expect((await part(container, 'L_F1_F2_0')).hasAttribute('data-open')).toBe(true)
  expect((await part(container, 'L_F2_F3_0')).hasAttribute('data-open')).toBe(false)
  expect(screen.getByRole('button', { name: 'Open app/main.py:9' }).getAttribute('aria-pressed')).toBe('true')
})

test('the list still works when the picture cannot be drawn', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  const { onOpen } = show({ diagram: { ...diagram, mermaid: 'flowchart TB\n  F1 --' } })
  expect((await screen.findByRole('alert')).textContent).toContain('could not draw')
  fireEvent.click(screen.getByRole('button', { name: 'Open app/orders.py:20' }))
  expect(onOpen).toHaveBeenCalledWith({ path: 'app/orders.py', start: 20, end: 20 })
  vi.restoreAllMocks()
})

test('the diagram can be zoomed', async () => {
  const { container } = show()
  await part(container, 'F1')
  const width = () => parseFloat(container.querySelector('.diagram').style.width)
  const before = width()
  fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
  expect(width()).toBeGreaterThan(before)
  fireEvent.click(screen.getByRole('button', { name: 'Zoom out' }))
  expect(width()).toBeCloseTo(before)
  Object.defineProperty(screen.getByRole('group', { name: /^Diagram/ }), 'clientWidth', { value: 200 })
  fireEvent.click(screen.getByRole('button', { name: 'Fit to width' }))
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
  const { container } = show()
  await part(container, 'F1')
  expect(await problems()).toEqual([])
})
