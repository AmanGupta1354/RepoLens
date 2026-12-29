import { readFileSync } from 'node:fs'
import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { PALETTES } from '../background/palettes.js'
import ThemeSwitch from '../components/ThemeSwitch.jsx'
import { THEMES } from '../theme.js'
import { problems } from './accessibility.js'
import { useScreen } from './fakes.jsx'

const root = document.documentElement
const radio = (name) => screen.getByRole('radio', { name })

afterEach(() => {
  delete root.dataset.theme
  localStorage.clear()
})

test('the switch has three places, and starts with the dark theme', async () => {
  render(<ThemeSwitch />)
  expect(screen.getByRole('group', { name: 'Color theme' })).toBeTruthy()
  expect(screen.getAllByRole('radio').map((one) => [one.value, one.checked])).toEqual([
    ['light', false],
    ['eclipse', false],
    ['dark', true],
  ])
  expect(await problems({ wholePage: false })).toEqual([])
})

test('a choice changes the page at once and is remembered', () => {
  render(<ThemeSwitch />)
  for (const [name, theme] of [['Light', 'light'], ['Eclipse', 'eclipse'], ['Dark', 'dark']]) {
    fireEvent.click(radio(name))
    expect(root.dataset.theme).toBe(theme)
    expect(localStorage.getItem('repolens-theme')).toBe(theme)
    expect(radio(name).checked).toBe(true)
  }
})

test('the switch also works when the browser does not allow storage', () => {
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  render(<ThemeSwitch />)
  fireEvent.click(radio('Light'))
  expect(root.dataset.theme).toBe('light')
})

test('one theme fades into the next, and a skipped fade is not an error', async () => {
  document.startViewTransition = vi.fn((change) => {
    change()
    return { ready: Promise.reject(new Error('skipped')) }
  })
  render(<ThemeSwitch />)
  fireEvent.click(radio('Light'))
  expect(root.dataset.theme).toBe('light')
  useScreen(1440, { still: true })
  fireEvent.click(radio('Eclipse')) // with reduced motion it changes at once
  expect(root.dataset.theme).toBe('eclipse')
  expect(document.startViewTransition).toHaveBeenCalledTimes(1)
  delete document.startViewTransition
})

test('an unknown stored theme counts as dark', () => {
  root.dataset.theme = 'purple'
  render(<ThemeSwitch />)
  expect(radio('Dark').checked).toBe(true)
})

test('the page sets the stored theme before it is drawn', () => {
  const script = readFileSync('index.html', 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1]
  localStorage.setItem('repolens-theme', 'eclipse')
  new Function(script)()
  expect(root.dataset.theme).toBe('eclipse')
})

// --- the colours, read from the style sheet ---

const CSS = readFileSync('src/styles/themes.css', 'utf8')
const BLOCKS = { dark: ':root {', eclipse: ":root[data-theme='eclipse'] {", light: ":root[data-theme='light'] {" }

function coloursOf(theme) {
  const start = CSS.indexOf(BLOCKS[theme])
  const block = CSS.slice(start, CSS.indexOf('}', start))
  return Object.fromEntries([...block.matchAll(/--([\w-]+): (#[0-9a-f]{6});/g)].map(([, name, value]) => [name, value]))
}

// The formula of the accessibility rules (WCAG): 1 is no difference at all, 21 is black on white.
function contrast(a, b) {
  const light = (colour) => {
    const [red, green, blue] = [1, 3, 5].map((at) => {
      const part = parseInt(colour.slice(at, at + 2), 16) / 255
      return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4
    })
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue
  }
  const [low, high] = [light(a), light(b)].sort((x, y) => x - y)
  return (high + 0.05) / (low + 0.05)
}

test.each(THEMES)('every colour of the %s theme is readable on every surface', (theme) => {
  const colours = coloursOf(theme)
  const tooFaint = []
  for (const surface of ['bg', 'panel', 'panel-deep']) {
    for (const name of ['text', 'muted', 'accent', 'accent-strong', 'amber', 'coral', 'mint'])
      if (contrast(colours[name], colours[surface]) < 4.5) tooFaint.push(`${name} on ${surface}`)
    if (contrast(colours.edge, colours[surface]) < 3) tooFaint.push(`edge on ${surface}`)
  }
  for (const button of ['accent', 'accent-strong'])
    if (contrast(colours['on-accent'], colours[button]) < 4.5) tooFaint.push(`on-accent on ${button}`)
  expect(tooFaint).toEqual([])
})

test('every theme has its own background', () => {
  expect(Object.keys(PALETTES).sort()).toEqual([...THEMES].sort())
})
