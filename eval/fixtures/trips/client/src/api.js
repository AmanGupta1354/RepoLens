// Requests to the server. Errors carry a message for the user.

async function request(path, options) {
  const response = await fetch(`/api${path}`, options)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(body?.error ?? 'The server has a problem. Please try again.')
  }
  return response
}

const post = (path, body) =>
  request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const getTrip = async (id) => (await request(`/trips/${encodeURIComponent(id)}`)).json()
export const addTrip = async (trip) => (await post('/trips', trip)).json()
export const addExpense = (id, expense) => post(`/trips/${encodeURIComponent(id)}/expenses`, expense)
export const addComment = (id, comment) => post(`/trips/${encodeURIComponent(id)}/comments`, comment)
export const exportUrl = (id) => `/api/trips/${encodeURIComponent(id)}/export.csv`
