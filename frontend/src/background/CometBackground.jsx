// The moving network behind every page. It is mounted once, so it goes on when the page changes.
import { useEffect, useRef } from 'react'
import repolens from '../data/repolens.json'
import { useReducedMotion } from '../useMedia.js'
import { createScene } from './scene.js'

const LONGEST_STEP = 0.05 // seconds; after a pause the comets go on instead of jumping

export default function CometBackground({ quiet }) {
  const canvas = useRef(null)
  const scene = useRef(null)
  const still = useReducedMotion()

  useEffect(() => {
    const context = canvas.current.getContext('2d')
    if (!context) return // a browser without canvas shows the plain colour
    const current = createScene(canvas.current, context, repolens.graph)
    scene.current = current
    const fit = () => current.resize(window.innerWidth, window.innerHeight, Math.min(2, window.devicePixelRatio || 1))

    if (still) {
      const drawOnce = () => {
        fit()
        current.draw()
      }
      drawOnce()
      window.addEventListener('resize', drawOnce)
      return () => window.removeEventListener('resize', drawOnce)
    }

    let frame = 0
    let last = 0
    function tick(now) {
      current.advance(Math.min(LONGEST_STEP, last ? (now - last) / 1000 : 0))
      last = now
      current.draw()
      frame = requestAnimationFrame(tick)
    }
    function start() {
      cancelAnimationFrame(frame)
      last = 0
      if (!document.hidden) frame = requestAnimationFrame(tick)
    }
    fit()
    start()
    window.addEventListener('resize', fit)
    document.addEventListener('visibilitychange', start)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('resize', fit)
      document.removeEventListener('visibilitychange', start)
    }
  }, [still])

  useEffect(() => {
    scene.current?.setQuiet(quiet, still)
    if (still) scene.current?.draw()
  }, [quiet, still])

  return <canvas ref={canvas} className="comets" aria-hidden="true" />
}
