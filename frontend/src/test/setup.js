// What jsdom, the browser of the tests, does not have. Runs before every test file.
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'
import { useScreen } from './fakes.jsx'

HTMLCanvasElement.prototype.getContext = () => null // the comets are tested without a canvas
HTMLDialogElement.prototype.showModal ??= function () {
  this.open = true
  this.querySelector('button')?.focus()
}
HTMLDialogElement.prototype.close ??= function () {
  this.open = false
  this.dispatchEvent(new Event('close'))
}

beforeEach(() => useScreen(1440))
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})
