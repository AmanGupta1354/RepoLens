import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App.jsx'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('lists providers and the reason one is unavailable', async () => {
  const providers = [
    { name: 'groq', usable: true, reason: null },
    { name: 'nvidia', usable: false, reason: 'NVIDIA_API_KEY is not set in .env' },
  ]
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, json: async () => ({ status: 'ok', providers }) })))
  render(<App />)
  expect(await screen.findByText('Key found, not tested')).toBeTruthy()
  expect(screen.getByText('Not available: NVIDIA_API_KEY is not set in .env')).toBeTruthy()
})

test('says so when the backend is down', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 502 })))
  render(<App />)
  expect((await screen.findByRole('alert')).textContent).toContain('did not respond')
})

test('always shows the public-repositories notice', () => {
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
  render(<App />)
  expect(screen.getByText(/Public repositories only/)).toBeTruthy()
})
