// Draws the comet network on a canvas. The glows are drawn once into small pictures and then only copied, which is
// much faster than blurring them again in every frame.
import { alongTail, drifted, layOut, move, neighboursOf, newComet, seededRandom } from './network.js'

const EDGE = 60 // the graph is a little larger than the screen, so it has no visible end
const TAIL_SPACING = 2.5
const NAME_EVERY = 5

function paint(width, height, sharpness, draw) {
  const picture = document.createElement('canvas')
  picture.width = Math.ceil(width * sharpness)
  picture.height = Math.ceil(height * sharpness)
  const context = picture.getContext('2d')
  context.scale(sharpness, sharpness)
  draw(context)
  return picture
}

function glow(sharpness, stops) {
  return paint(64, 64, sharpness, (context) => {
    const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32)
    for (const [offset, colour] of stops) gradient.addColorStop(offset, colour)
    context.fillStyle = gradient
    context.fillRect(0, 0, 64, 64)
  })
}

const softGlow = (rgb) => [
  [0, `rgba(${rgb}, 0.9)`],
  [0.25, `rgba(${rgb}, 0.35)`],
  [0.6, `rgba(${rgb}, 0.07)`],
  [1, `rgba(${rgb}, 0)`],
]
const hotCore = (rgb) => [
  [0, `rgba(${rgb}, 1)`],
  [0.3, `rgba(${rgb}, 0.85)`],
  [1, `rgba(${rgb}, 0)`],
]

const cometsFor = (width) => (width < 700 ? 6 : width < 1100 ? 10 : width < 1500 ? 12 : 14)

export function createScene(canvas, context, graph, firstPalette) {
  const neighbours = neighboursOf(graph.files.length, graph.links)
  const random = seededRandom(7)
  const nodeGlow = new Array(graph.files.length).fill(0)
  const comets = []
  let homes = []
  let points = []
  let [width, height, sharpness] = [0, 0, 1]
  let palette = firstPalette
  let glows
  let hot
  let names = []
  let time = 0
  let quiet = false
  let brightness = 1

  const target = (index) => (index < (quiet ? cometsFor(width) / 2 : cometsFor(width)) ? 1 : 0)

  function advance(seconds) {
    time += seconds
    points = homes.map((home, index) => drifted(home, index, time))
    const ease = 1 - Math.exp(-seconds * 1.6)
    brightness += ((quiet ? 0.5 : 1) - brightness) * ease
    nodeGlow.forEach((value, index) => (nodeGlow[index] = value * Math.exp(-seconds * 2.2)))
    comets.forEach((comet, index) => {
      comet.strength += (target(index) - comet.strength) * ease // comets fade in and out, they never pop up
      for (const file of move(comet, seconds, points, neighbours, random))
        nodeGlow[file] = Math.max(nodeGlow[file], comet.strength)
    })
  }

  // The new size gets a new layout, so the graph always fills the screen. The comets go on from the same files.
  function resize(newWidth, newHeight, newSharpness) {
    if (newWidth === width && newHeight === height && newSharpness === sharpness) return
    const newLayout = newWidth !== width || Math.abs(newHeight - height) > 120 // not when a phone hides its address bar
    ;[width, height] = [newWidth, newHeight]
    canvas.width = Math.round(width * newSharpness)
    canvas.height = Math.round(height * newSharpness)
    if (newSharpness !== sharpness || !hot) {
      sharpness = newSharpness
      preparePictures()
    }
    if (!newLayout) return
    homes = layOut(graph.files.length, graph.links, width + 2 * EDGE, height + 2 * EDGE, seededRandom(11)).map((home) => ({
      x: home.x - EDGE,
      y: home.y - EDGE,
    }))
    while (comets.length < cometsFor(width)) comets.push(newComet(comets.length, neighbours, random))
    comets.forEach((comet) => (comet.trail = []))
    for (let i = 0; i < 150; i++) advance(1 / 50) // three seconds nobody sees, so every comet starts with its full tail
  }

  function preparePictures() {
    glows = Object.fromEntries(Object.entries(palette.comets).map(([name, rgb]) => [name, glow(sharpness, softGlow(rgb))]))
    hot = glow(sharpness, hotCore(palette.core))
    writeNames()
  }

  function writeNames() {
    names = graph.files.flatMap((path, index) => {
      if (index % NAME_EVERY !== 0) return []
      const text = path.split('/').at(-1)
      const nameWidth = text.length * 6.7 + 4
      const picture = paint(nameWidth, 16, sharpness, (pen) => {
        pen.font = "11px 'JetBrains Mono Variable', monospace"
        pen.fillStyle = `rgba(${palette.network}, 0.42)`
        pen.fillText(text, 0, 12)
      })
      return [{ index, picture, width: nameWidth }]
    })
  }

  function stamp(picture, { x, y }, radius, alpha) {
    context.globalAlpha = alpha
    context.drawImage(picture, x - radius, y - radius, radius * 2, radius * 2)
  }

  function draw() {
    context.setTransform(sharpness, 0, 0, sharpness, 0, 0)
    context.globalCompositeOperation = 'source-over'
    context.globalAlpha = brightness
    context.clearRect(0, 0, width, height)

    context.strokeStyle = `rgba(${palette.network}, 0.13)`
    context.lineWidth = 1
    context.beginPath()
    for (const [a, b] of graph.links) {
      context.moveTo(points[a].x, points[a].y)
      context.lineTo(points[b].x, points[b].y)
    }
    context.stroke()
    context.fillStyle = `rgba(${palette.network}, 0.4)`
    context.beginPath()
    for (const { x, y } of points) {
      context.moveTo(x + 2, y)
      context.arc(x, y, 2, 0, Math.PI * 2)
    }
    context.fill()
    for (const name of names) context.drawImage(name.picture, points[name.index].x + 8, points[name.index].y - 8, name.width, 16)

    context.globalCompositeOperation = palette.blend
    nodeGlow.forEach((value, index) => value > 0.02 && stamp(glows.main, points[index], 20, value * 0.75 * brightness))
    for (const comet of comets) {
      const light = comet.strength * brightness
      if (light < 0.01 || comet.trail.length === 0) continue
      for (const mark of alongTail(comet, TAIL_SPACING)) {
        const left = 1 - mark.part
        stamp(glows[comet.colour], mark, 1.5 + 8 * left ** 1.4, 0.34 * left ** 1.7 * light)
        if (mark.part < 0.45) stamp(hot, mark, 0.6 + 2.2 * (1 - mark.part / 0.45), 0.3 * (1 - mark.part / 0.45) ** 1.5 * light)
      }
      stamp(glows[comet.colour], comet.trail[0], 24, 0.75 * light)
      stamp(hot, comet.trail[0], 5, light)
    }
    context.globalAlpha = 1
  }

  return {
    advance,
    draw,
    resize,
    setPalette(value) {
      palette = value
      preparePictures()
    },
    setQuiet(value, atOnce) {
      quiet = value
      if (!atOnce) return
      brightness = quiet ? 0.5 : 1
      comets.forEach((comet, index) => (comet.strength = target(index)))
    },
  }
}
