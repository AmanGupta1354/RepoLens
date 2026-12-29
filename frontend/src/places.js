// Small helpers for places in the code and for findings, shared by all parts of the report.
// A place is {path, start, end}. Without lines (null) it means the whole file.
export const wholeFile = (path) => ({ path, start: null, end: null })
export const lineOf = (path, line) => ({ path, start: line, end: line })
export const placeOf = ({ path, start, end }) => ({ path, start, end })

export const samePlace = (a, b) => Boolean(a && b) && a.path === b.path && a.start === b.start && a.end === b.end

export const linesOf = ({ start, end }) => (!start ? '' : start === end ? `:${start}` : `:${start}-${end}`)

export const inWords = ({ path, start, end }) =>
  !start ? path : start === end ? `${path}, line ${start}` : `${path}, lines ${start} to ${end}`

// The last two parts are enough to recognise a file.
export const shortPath = (path) => path.split('/').slice(-2).join('/')

export const count = (number, word) => `${number} ${word}${number === 1 ? '' : 's'}`

const ORDER = ['high', 'medium', 'low']
export const SEVERITY = { high: 'High', medium: 'Medium', low: 'Low' }

export const bySeverity = (findings) => [...findings].sort((a, b) => ORDER.indexOf(a.severity) - ORDER.indexOf(b.severity))

// Everything that the second model did not reject. All numbers on the page count these.
export const openFindings = (review) => bySeverity((review?.findings ?? []).filter((finding) => finding.label !== 'REJECTED'))

export function countByFile(findings) {
  const counts = new Map()
  for (const { path } of findings) counts.set(path, (counts.get(path) ?? 0) + 1)
  return counts
}
