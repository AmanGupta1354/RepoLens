// The colour theme. <html data-theme> is the only place where it is kept while the page is open: the styles read it
// there, and so does this file. index.html sets it before the first paint, so the page never flashes in another theme.
import { useSyncExternalStore } from 'react'

export const THEMES = ['light', 'eclipse', 'dark']
const STORED_AS = 'repolens-theme' // index.html uses the same name
const listeners = new Set()

export function currentTheme() {
  const { theme } = document.documentElement.dataset
  return THEMES.includes(theme) ? theme : 'dark'
}

function change(theme) {
  document.documentElement.dataset.theme = theme
  listeners.forEach((listener) => listener())
}

export function chooseTheme(theme) {
  try {
    localStorage.setItem(STORED_AS, theme)
  } catch {
    // The browser does not allow storage. The theme then lasts until the page is closed.
  }
  const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  if (!document.startViewTransition || still) return change(theme) // older browsers change at once
  // A second click during the fade skips the rest of it. That is fine, so it must not count as an error.
  document.startViewTransition(() => change(theme)).ready.catch(() => {})
}

function subscribe(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export const useTheme = () => useSyncExternalStore(subscribe, currentTheme)
