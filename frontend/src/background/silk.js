// Paints folds of silk. A fold is a bundle of thin threads between two curves. Near the first curve, where the cloth
// turns towards the light, the threads are bright. Towards the second curve they fade away.
import { seededRandom } from './network.js'

// `edge` and `far` are the two curves, in parts of the width and the height: a start, and then three points for every
// piece. `light` says how much light falls on the fold from left to right.
const FOLDS = [
  {
    // comes down from the left, turns, and rises to the right
    light: [[0, 1], [0.3, 0.55], [1, 1]],
    edge: [[-0.02, 0.12], [0.1, 0.3], [0.18, 0.4], [0.27, 0.405], [0.48, 0.41], [0.78, 0.3], [1.02, 0.13]],
    far: [[-0.02, 0.66], [0.1, 0.62], [0.2, 0.56], [0.3, 0.52], [0.5, 0.5], [0.78, 0.46], [1.02, 0.4]],
  },
  {
    // sweeps up from the bottom left and runs out to the right as a thin line
    light: [[0, 1], [0.45, 0.8], [0.62, 0.2], [1, 0.12]],
    edge: [[-0.02, 1.02], [0.13, 0.82], [0.38, 0.78], [0.52, 0.6], [0.6, 0.5], [0.8, 0.46], [1.02, 0.42]],
    far: [[-0.02, 0.62], [0.14, 0.64], [0.3, 0.62], [0.44, 0.53], [0.58, 0.46], [0.8, 0.43], [1.02, 0.4]],
  },
]
const THREADS = 170
const SHINE = [[34, 0.05], [16, 0.09], [6, 0.2], [1.6, 0.8]] // width in pixels and strength, drawn over each other

const between = (a, b, part) => a.map(([x, y], i) => [x + (b[i][0] - x) * part, y + (b[i][1] - y) * part])

function shaded(context, width, rgb, light) {
  const gradient = context.createLinearGradient(0, 0, width, 0)
  for (const [place, strength] of light) gradient.addColorStop(place, `rgba(${rgb}, ${strength})`)
  return gradient
}

function trace(context, curve, width, height) {
  const [first, ...rest] = curve.map(([x, y]) => [x * width, y * height])
  context.beginPath()
  context.moveTo(...first)
  for (let i = 0; i < rest.length; i += 3) context.bezierCurveTo(...rest[i], ...rest[i + 1], ...rest[i + 2])
}

export function paintSilk(context, width, height, { blend, silk }) {
  const random = seededRandom(5) // the same folds at every visit
  context.clearRect(0, 0, width, height)
  context.globalCompositeOperation = blend
  for (const { edge, far, light } of FOLDS) {
    context.strokeStyle = shaded(context, width, silk.thread, light)
    for (let i = 0; i < THREADS; i++) {
      const part = i / THREADS
      context.globalAlpha = silk.strength * (1 - part) ** 2 * (0.3 + 0.7 * random())
      context.lineWidth = 1 + random() * 2.4
      trace(context, between(edge, far, part ** 1.4), width, height)
      context.stroke()
    }
    context.strokeStyle = shaded(context, width, silk.shine, light)
    trace(context, edge, width, height)
    for (const [thickness, strength] of SHINE) {
      context.globalAlpha = strength * silk.glow
      context.lineWidth = thickness
      context.stroke()
    }
  }
  context.globalAlpha = 1
}
