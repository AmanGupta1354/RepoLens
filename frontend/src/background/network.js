// The maths of the comet network: where the files stand, and how a comet travels from file to file.
// No drawing here, so the tests can check that a comet never jumps.

// A small random generator with a fixed start, so the graph looks the same on every visit.
export function seededRandom(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function neighboursOf(count, links) {
  const lists = Array.from({ length: count }, () => [])
  for (const [a, b] of links) {
    lists[a].push(b)
    lists[b].push(a)
  }
  return lists
}

const distance = (a, b) => Math.hypot(b.x - a.x, b.y - a.y)

// Places the files so that linked ones are close and all of them fill the area. All files push each other away and
// links pull together, a little less in every round (the method of Fruchterman and Reingold).
export function layOut(count, links, width, height, random) {
  const points = Array.from({ length: count }, () => ({ x: random() * width, y: random() * height }))
  const ideal = Math.sqrt((width * height) / count)
  const rounds = 260
  for (let round = 0; round < rounds; round++) {
    const pushes = points.map(() => ({ x: 0, y: 0 }))
    const push = (index, other, force) => {
      const gap = Math.max(1, distance(points[index], points[other]))
      pushes[index].x += ((points[index].x - points[other].x) / gap) * force
      pushes[index].y += ((points[index].y - points[other].y) / gap) * force
    }
    for (let a = 0; a < count; a++) {
      for (let b = 0; b < count; b++) {
        if (a !== b) push(a, b, (ideal * ideal) / Math.max(1, distance(points[a], points[b])))
      }
    }
    for (const [a, b] of links) {
      const pull = (-0.55 * distance(points[a], points[b]) ** 2) / ideal
      push(a, b, pull)
      push(b, a, pull)
    }
    const longestStep = ideal * 0.6 * (1 - round / rounds)
    points.forEach((point, index) => {
      const size = Math.max(0.01, Math.hypot(pushes[index].x, pushes[index].y))
      const step = Math.min(size, longestStep) / size
      point.x = Math.min(width, Math.max(0, point.x + pushes[index].x * step))
      point.y = Math.min(height, Math.max(0, point.y + pushes[index].y * step))
    })
  }
  return points
}

// The graph drifts: every file swings slowly around its place, each at its own time.
export function drifted(home, index, seconds) {
  return {
    x: home.x + Math.sin(seconds * 0.07 + index * 1.7) * 11,
    y: home.y + Math.cos(seconds * 0.055 + index * 2.3) * 11,
  }
}

// Prefers the line that goes on in the same direction, and never turns back if there is another way.
export function nextFile(from, at, points, neighbours, random) {
  const ways = neighbours[at].filter((file) => file !== from)
  if (ways.length === 0) return from
  const angle = Math.atan2(points[at].y - points[from].y, points[at].x - points[from].x)
  const weights = ways.map((way) => {
    const turn = Math.atan2(points[way].y - points[at].y, points[way].x - points[at].x) - angle
    return 0.08 + Math.max(0, Math.cos(turn)) ** 2
  })
  let pick = random() * weights.reduce((sum, weight) => sum + weight, 0)
  return ways[
    Math.max(
      0,
      weights.findIndex((weight) => (pick -= weight) <= 0),
    )
  ]
}

const COLOURS = ['violet', 'violet', 'amber', 'violet', 'violet', 'coral', 'violet', 'violet', 'amber', 'violet']

// A comet travels between the files `from` and `to`. `walked` is the way since `from` and `pace` is pixels per second in the
// middle of a line. `trail` holds where the head was, newest first, and `tail` is the length of the tail in pixels.
export function newComet(index, neighbours, random) {
  const from = Math.floor(random() * neighbours.length)
  return {
    from,
    to: neighbours[from][Math.floor(random() * neighbours[from].length)],
    walked: 0,
    pace: 85 + random() * 60,
    colour: COLOURS[index % COLOURS.length],
    tail: 120 + random() * 60,
    trail: [],
    strength: 1,
  }
}

function shorten(trail, length) {
  let walked = 0
  for (let i = 1; i < trail.length; i++) {
    walked += distance(trail[i - 1], trail[i])
    if (walked > length) {
      trail.length = i + 1 // one point more than needed, so the end of the tail is never cut
      return
    }
  }
}

// Moves a comet on. Returns the files that it reached.
export function move(comet, seconds, points, neighbours, random) {
  const reached = []
  let length = Math.max(1, distance(points[comet.from], points[comet.to]))
  // Slower near a file and faster between two of them. The speed is the same on both sides of a file.
  const done = Math.min(1, comet.walked / length)
  comet.walked += comet.pace * (0.6 + 0.4 * Math.sin(Math.PI * done)) * seconds

  while (comet.walked >= length) {
    comet.walked -= length
    comet.trail.unshift({ ...points[comet.to] }) // so the tail bends exactly at the file
    reached.push(comet.to)
    const next = nextFile(comet.from, comet.to, points, neighbours, random)
    comet.from = comet.to
    comet.to = next
    length = Math.max(1, distance(points[comet.from], points[comet.to]))
  }
  const part = comet.walked / length
  comet.trail.unshift({
    x: points[comet.from].x + (points[comet.to].x - points[comet.from].x) * part,
    y: points[comet.from].y + (points[comet.to].y - points[comet.from].y) * part,
  })
  shorten(comet.trail, comet.tail)
  return reached
}

// Points at equal distances along the tail, with their distance from the head as a part of its length (0 to 1).
export function alongTail(comet, spacing) {
  const marks = []
  let walked = 0
  let next = 0
  for (let i = 1; i < comet.trail.length; i++) {
    const [a, b] = [comet.trail[i - 1], comet.trail[i]]
    const gap = distance(a, b)
    while (next <= walked + gap && next < comet.tail) {
      const part = gap ? (next - walked) / gap : 0
      marks.push({ x: a.x + (b.x - a.x) * part, y: a.y + (b.y - a.y) * part, part: next / comet.tail })
      next += spacing
    }
    walked += gap
  }
  return marks
}
