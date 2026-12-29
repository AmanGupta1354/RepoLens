// Tells a component if a CSS media query matches, and when that changes.
import { useSyncExternalStore } from 'react'

export function useMedia(query) {
  return useSyncExternalStore(
    (onChange) => {
      const list = window.matchMedia?.(query)
      list?.addEventListener('change', onChange)
      return () => list?.removeEventListener('change', onChange)
    },
    () => window.matchMedia?.(query).matches ?? false,
  )
}

export const useReducedMotion = () => useMedia('(prefers-reduced-motion: reduce)')
