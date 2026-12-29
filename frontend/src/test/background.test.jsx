import { act, render } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import CometBackground from '../background/CometBackground.jsx'
import { useScreen } from './fakes.jsx'

// A canvas that draws nothing and counts how often it was cleared, which happens once in every picture.
function fakeCanvas() {
  const drawn = vi.fn()
  const pen = new Proxy({}, {
    get: (_, name) => (name === 'clearRect' ? drawn : name === 'createRadialGradient' ? () => ({ addColorStop() {} }) : () => {}),
    set: () => true,
  })
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(pen)
  const frames = []
  vi.stubGlobal('requestAnimationFrame', (next) => frames.push(next))
  vi.stubGlobal('cancelAnimationFrame', () => (frames.length = 0))
  return { drawn, frames }
}

test('the network moves, and stops while the browser tab is hidden', () => {
  const { drawn, frames } = fakeCanvas()
  render(<CometBackground quiet={false} />)
  for (let now = 16; now < 100; now += 16) act(() => frames.shift()(now))
  expect(drawn).toHaveBeenCalledTimes(6)
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
  act(() => document.dispatchEvent(new Event('visibilitychange')))
  expect(frames).toHaveLength(0)
  hidden.mockReturnValue(false)
  act(() => document.dispatchEvent(new Event('visibilitychange')))
  expect(frames).toHaveLength(1)
})

test('with reduced motion there is one picture that stands still', () => {
  useScreen(1440, { still: true })
  const { drawn, frames } = fakeCanvas()
  render(<CometBackground quiet={false} />)
  expect(drawn).toHaveBeenCalled()
  expect(frames).toHaveLength(0)
})
