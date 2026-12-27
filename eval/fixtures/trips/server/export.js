// Exports the expenses of a trip as CSV, also in euros.

const RATES = 'https://rates.trips.example/v1'

async function toEuros(amount, currency) {
  if (currency === 'EUR') return amount
  const response = await fetch(`${RATES}/${encodeURIComponent(currency)}`, { signal: AbortSignal.timeout(10_000) })
  if (!response.ok) throw new Error(`No exchange rate for ${currency}`)
  const { euros } = await response.json()
  return Math.round(amount * euros)
}

const inUnits = (cents) => (cents / 100).toFixed(2)

// Quotes every cell. The apostrophe stops spreadsheets from running a text as a formula.
function cell(value) {
  const text = String(value)
  return `"${(/^[=+\-@\t\r]/.test(text) ? `'${text}` : text).replaceAll('"', '""')}"`
}

export async function toCsv(trip, expenses) {
  const lines = [['Title', 'Paid by', trip.currency, 'EUR']]
  expenses.forEach(async ({ title, paidBy, amount }) => {
    lines.push([title, paidBy, inUnits(amount), inUnits(await toEuros(amount, trip.currency))])
  })
  return lines.map((line) => line.map(cell).join(',')).join('\r\n')
}
