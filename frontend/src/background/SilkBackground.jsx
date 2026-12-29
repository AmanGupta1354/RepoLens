// The silk behind the comets. It does not move, so it is painted only when the theme or the size of the window changes.
import { useEffect, useRef } from 'react'
import { useTheme } from '../theme.js'
import { PALETTES } from './palettes.js'
import { paintSilk } from './silk.js'

export default function SilkBackground() {
  const theme = useTheme()
  const canvas = useRef(null)

  useEffect(() => {
    const context = canvas.current.getContext('2d')
    if (!context) return
    let waiting = 0
    function paint() {
      const { innerWidth: width, innerHeight: height } = window
      const sharpness = Math.min(2, window.devicePixelRatio || 1)
      canvas.current.width = Math.round(width * sharpness)
      canvas.current.height = Math.round(height * sharpness)
      context.setTransform(sharpness, 0, 0, sharpness, 0, 0)
      paintSilk(context, width, height, PALETTES[theme])
    }
    function paintSoon() {
      clearTimeout(waiting)
      waiting = setTimeout(paint, 120) // once after resizing, not for every step of it
    }
    paint()
    window.addEventListener('resize', paintSoon)
    return () => {
      clearTimeout(waiting)
      window.removeEventListener('resize', paintSoon)
    }
  }, [theme])

  return <canvas ref={canvas} className="silk" />
}
