// The HTTP API, and the files of the client.
import express from 'express'
import { toCsv } from './export.js'
import { payments, typicalAmount } from './settle.js'
import { addComment, addExpense, addTrip, getComments, getExpenses, getTrip } from './store.js'

const app = express()
app.use(express.json({ limit: '20kb' }))
app.use(express.static('client/dist'))

const isText = (value, max = 200) => typeof value === 'string' && value.trim() !== '' && value.length <= max

app.param('tripId', (request, response, next, id) => {
  request.trip = getTrip(id)
  if (request.trip) next()
  else response.status(404).json({ error: 'This trip does not exist.' })
})

app.post('/api/trips', (request, response) => {
  const { name, currency, members } = request.body ?? {}
  const fine =
    isText(name) && /^[A-Z]{3}$/.test(currency) && Array.isArray(members) && members.length >= 2 && members.length <= 50 &&
    members.every((member) => isText(member)) && new Set(members).size === members.length
  if (!fine) return response.status(400).json({ error: 'A trip needs a name, a currency such as EUR and at least two different members.' })
  response.status(201).json({ id: addTrip({ name, currency, members }) })
})

app.get('/api/trips/:tripId', (request, response) => {
  const expenses = getExpenses(request.trip.id)
  response.json({
    ...request.trip,
    expenses,
    comments: getComments(request.trip.id),
    payments: payments(expenses, request.trip.members),
    typical: typicalAmount(expenses),
  })
})

app.post('/api/trips/:tripId/expenses', (request, response) => {
  const { title, paidBy, amount } = request.body ?? {}
  if (!isText(title) || !request.trip.members.includes(paidBy) || !Number.isSafeInteger(amount) || amount <= 0) {
    return response.status(400).json({ error: 'An expense needs a title, a member who paid and an amount in whole cents.' })
  }
  addExpense(request.trip.id, { title, paidBy, amount })
  response.status(201).end()
})

app.post('/api/trips/:tripId/comments', (request, response) => {
  const { author, text } = request.body ?? {}
  if (!request.trip.members.includes(author) || !isText(text, 2000)) {
    return response.status(400).json({ error: 'A comment needs a member as its author and a text.' })
  }
  addComment(request.trip.id, { author, text })
  response.status(201).end()
})

app.get('/api/trips/:tripId/export.csv', async (request, response) => {
  const csv = await toCsv(request.trip, getExpenses(request.trip.id))
  response.type('text/csv').attachment('expenses.csv').send(csv)
})

app.listen(process.env.PORT ?? 3000)
