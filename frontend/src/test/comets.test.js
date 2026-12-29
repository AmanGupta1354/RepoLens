import { expect, test } from 'vitest'
import { alongTail, layOut, move, neighboursOf, newComet, nextFile, seededRandom } from '../background/network.js'
import repolens from '../data/repolens.json'

const { files, links } = repolens.graph
const neighbours = neighboursOf(files.length, links)
const [width, height] = [1440, 900]
const points = layOut(files.length, links, width, height, seededRandom(11))
const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y)

test('the network is the real graph of RepoLens: about 50 files, and each one has a line', () => {
  expect(files.length).toBeGreaterThanOrEqual(40)
  expect(files.length).toBeLessThanOrEqual(60)
  expect(neighbours.every((list) => list.length > 0)).toBe(true)
  expect(points.every(({ x, y }) => x >= 0 && x <= width && y >= 0 && y <= height)).toBe(true)
})

test('a comet never jumps, always follows a line, and keeps its tail', () => {
  const random = seededRandom(3)
  for (let index = 0; index < 14; index++) {
    const comet = newComet(index, neighbours, random)
    let before = null
    let visited = 0
    let longest = 0 // checked once after the minute, because 100,000 checks take seconds on a busy computer
    let astray = 0
    for (let frame = 0; frame < 3600; frame++) { // one minute
      visited += move(comet, 1 / 60, points, neighbours, random).length
      if (!neighbours[comet.from].includes(comet.to)) astray++
      const head = comet.trail[0]
      if (before) longest = Math.max(longest, distance(head, before))
      before = head
    }
    expect(astray).toBe(0)
    expect(longest).toBeLessThan(comet.pace / 60 + 0.01)
    expect(visited).toBeGreaterThan(5)
    const marks = alongTail(comet, 2.5)
    expect(marks[0]).toMatchObject({ part: 0, x: comet.trail[0].x })
    const length = marks.slice(1).reduce((sum, mark, i) => sum + distance(mark, marks[i]), 0)
    expect(comet.tail).toBeGreaterThanOrEqual(120)
    expect(comet.tail).toBeLessThanOrEqual(180)
    expect(marks.at(-1).part).toBeGreaterThan(0.97) // the tail is always complete
    expect(length).toBeLessThanOrEqual(comet.tail + 0.01)
  }
})

test('a comet turns back only at a dead end', () => {
  const corner = [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 200, y: 0 }]
  const line = neighboursOf(3, [[0, 1], [1, 2]])
  expect(nextFile(0, 1, corner, line, Math.random)).toBe(2)
  expect(nextFile(1, 2, corner, line, Math.random)).toBe(1)
})
