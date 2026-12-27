import { useState } from 'react'
import NewTrip from './NewTrip.jsx'
import TripPage from './TripPage.jsx'

const KEY = 'my-trips'
const load = () => JSON.parse(localStorage.getItem(KEY) ?? '[]')

// Remembers in this browser which trips the user knows: [{ id, name }].
export default function App() {
  const [trips, setTrips] = useState(load)
  const [current, setCurrent] = useState(trips[0]?.id ?? null)

  function open(trip) {
    const next = [trip, ...trips.filter((one) => one.id !== trip.id)]
    localStorage.setItem(KEY, JSON.stringify(next))
    setTrips(next)
    setCurrent(trip.id)
  }

  return (
    <>
      <nav>
        {trips.map((trip) => (
          <button key={trip.id} type="button" aria-pressed={trip.id === current} onClick={() => setCurrent(trip.id)}>
            {trip.name}
          </button>
        ))}
        <button type="button" onClick={() => setCurrent(null)}>New trip</button>
      </nav>
      <main>{current ? <TripPage tripId={current} /> : <NewTrip onCreated={open} />}</main>
    </>
  )
}
