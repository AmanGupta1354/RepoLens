// Used by the tests only: asks axe, a well-known checker, for accessibility problems in what is on the page.
import axe from 'axe-core'

export async function problems({ wholePage = true } = {}) {
  // Colours need a real browser: check them there. A test that draws only a part has no landmarks around it.
  const rules = { 'color-contrast': { enabled: false }, region: { enabled: wholePage } }
  const { violations, incomplete } = await axe.run(document.body, { rules })
  // axe is not sure about names on elements that screen readers may skip, but they are always a mistake here.
  const ignored = incomplete.filter((one) => one.id === 'aria-prohibited-attr')
  return [...violations, ...ignored].map((one) => `${one.id}: ${one.nodes[0].html}`)
}
