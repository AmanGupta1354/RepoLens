import { readdirSync, readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { buildTree } from '../fileTree.js'
import { countByFile, openFindings } from '../places.js'
import { clock, stepsOf } from '../steps.js'
import { file, finding, stage, STAGES } from './fakes.jsx'

const at = (seconds) => new Date(Date.UTC(2026, 0, 1, 0, 0, seconds)).toISOString()
const progress = (status, changes = {}) => ({ status, stages: STAGES.map((name) => ({ ...stage(name, 'waiting'), ...changes[name] })) })
const step = (label, ...rest) => stepsOf(progress(...rest), Date.UTC(2026, 0, 1, 0, 0, 30)).find((one) => one.label === label)

test('buildTree nests folders and sorts by name', () => {
  const tree = buildTree([file('b/y/2.js'), file('b/1.js'), file('a.js')])
  expect(tree.files.map((one) => one.name)).toEqual(['a.js'])
  expect(tree.folders[0].folders[0].files[0].name).toBe('2.js')
})

test('every stage of the pipeline belongs to exactly one step', () => {
  const all = Object.fromEntries(STAGES.map((name) => [name, { status: 'done', started_at: at(0), finished_at: at(1) }]))
  const steps = stepsOf(progress('complete', all), 0)
  expect(steps.map((one) => one.label)).toEqual([
    'Read the code', 'Explain the project', 'Map the architecture', 'Write the summary', 'Check the findings', 'Prepare chat',
  ])
  expect(steps.reduce((sum, one) => sum + one.seconds, 0)).toBe(STAGES.length)
  expect(steps.every((one) => one.status === 'done')).toBe(true)
})

test('a step runs while one of its stages runs, and counts its time', () => {
  const changes = { download: { status: 'done', started_at: at(0), finished_at: at(5) }, secrets: { status: 'running', started_at: at(20) } }
  expect(step('Read the code', 'running', changes)).toMatchObject({ status: 'running', detail: 'Hiding keys and passwords', seconds: 15 })
  expect(step('Write the summary', 'running', changes).status).toBe('waiting')
  expect([clock(5), clock(75)]).toEqual(['0:05', '1:15'])
})

test('a stopped analysis has no step that looks as if it still runs', () => {
  const changes = { download: { status: 'done' }, secrets: { status: 'failed', detail: 'Stopped' } }
  expect(step('Read the code', 'cancelled', changes)).toMatchObject({ status: 'failed', detail: 'Stopped' })
})

test('findings are counted without the rejected ones, the most serious first', () => {
  const findings = [finding('R1', { severity: 'low' }), finding('R2', { label: 'REJECTED' }), finding('R3', { path: 'b.py' })]
  const open = openFindings({ findings })
  expect(open.map((one) => one.id)).toEqual(['R3', 'R1'])
  expect([...countByFile(open)]).toEqual([['b.py', 1], ['app/tools.py', 1]])
  expect(openFindings(null)).toEqual([])
})

test('no part of the page is made from HTML text', () => {
  const sources = readdirSync('src', { recursive: true }).filter((name) => /\.jsx?$/.test(name) && !name.startsWith('test'))
  expect(sources.length).toBeGreaterThan(30)
  for (const name of sources) expect(readFileSync(`src/${name}`, 'utf8'), name).not.toMatch(/dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML/)
})
