// Used by the tests only: asks axe, a well-known checker, for accessibility problems in what is on the page.
import axe from 'axe-core'

export async function problems(container = document.body) {
  // Colours need a real browser. Landmarks need the whole page, and most tests show only a part of it.
  const skip = { enabled: false }
  const { violations, incomplete } = await axe.run(container, { rules: { 'color-contrast': skip, region: skip } })
  // axe is not sure about names on elements that screen readers may skip, but they are always a mistake here.
  const ignored = incomplete.filter((one) => one.id === 'aria-prohibited-attr')
  return [...violations, ...ignored].map((one) => `${one.id}: ${one.nodes[0].html}`)
}
