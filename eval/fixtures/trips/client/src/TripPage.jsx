import { useEffect, useState } from 'react'
import { addComment, addExpense, exportUrl, getTrip } from './api.js'
import Comments from './Comments.jsx'
import ExpenseForm from './ExpenseForm.jsx'
import { format } from './money.js'

export default function TripPage({ tripId }) {
  const [trip, setTrip] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    getTrip(tripId).then(setTrip, (problem) => setError(problem.message))
  }, [])

  // Saves something and then shows the new state of the trip. Returns whether it worked.
  async function save(action) {
    try {
      await action()
      setTrip(await getTrip(tripId))
      setError(null)
      return true
    } catch (problem) {
      setError(problem.message)
      return false
    }
  }

  if (!trip) return <p role="status">{error ?? 'Loading...'}</p>
  return (
    <article>
      <h1>{trip.name}</h1>
      {error && <p role="alert">{error}</p>}
      <ul>
        {trip.expenses.map((expense) => (
          <li key={expense.id}>
            {expense.title}: {format(expense.amount, trip.currency)}, paid by {expense.paidBy}
          </li>
        ))}
      </ul>
      {trip.typical !== null && <p>A typical expense: {format(trip.typical, trip.currency)}</p>}
      <ExpenseForm members={trip.members} onAdd={(expense) => save(() => addExpense(tripId, expense))} />

      <h2>Who owes whom</h2>
      <ul>
        {trip.payments.map(({ from, to, amount }) => (
          <li key={`${from} ${to}`}>{from} pays {to} {format(amount, trip.currency)}</li>
        ))}
      </ul>
      <a href={exportUrl(tripId)}>Export as CSV</a>

      <Comments comments={trip.comments} members={trip.members} onAdd={(comment) => save(() => addComment(tripId, comment))} />
    </article>
  )
}
