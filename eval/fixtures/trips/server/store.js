// Trips, expenses and comments in SQLite.
import { randomUUID } from 'node:crypto'
import { DatabaseSync } from 'node:sqlite'

const db = new DatabaseSync(process.env.TRIPS_DB ?? 'trips.db')
db.exec(`
  PRAGMA foreign_keys = ON;
  CREATE TABLE IF NOT EXISTS trips (id TEXT PRIMARY KEY, name TEXT NOT NULL, currency TEXT NOT NULL, members TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY, trip_id TEXT NOT NULL REFERENCES trips(id), title TEXT NOT NULL,
    paid_by TEXT NOT NULL, amount INTEGER NOT NULL
  );
  CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY, trip_id TEXT NOT NULL REFERENCES trips(id), author TEXT NOT NULL, text TEXT NOT NULL
  );
`)

export function addTrip({ name, currency, members }) {
  const id = randomUUID() // cannot be guessed, because it is all that protects a trip
  db.prepare('INSERT INTO trips (id, name, currency, members) VALUES (?, ?, ?, ?)').run(id, name, currency, JSON.stringify(members))
  return id
}

export function getTrip(id) {
  const trip = db.prepare('SELECT * FROM trips WHERE id = ?').get(id)
  return trip && { ...trip, members: JSON.parse(trip.members) }
}

export const getExpenses = (tripId) =>
  db.prepare('SELECT id, title, paid_by AS paidBy, amount FROM expenses WHERE trip_id = ? ORDER BY id').all(tripId)

export function addExpense(tripId, { title, paidBy, amount }) {
  db.prepare('INSERT INTO expenses (trip_id, title, paid_by, amount) VALUES (?, ?, ?, ?)').run(tripId, title, paidBy, amount)
}

export const getComments = (tripId) =>
  db.prepare('SELECT id, author, text FROM comments WHERE trip_id = ? ORDER BY id').all(tripId)

export function addComment(tripId, { author, text }) {
  db.prepare('INSERT INTO comments (trip_id, author, text) VALUES (?, ?, ?)').run(tripId, author, text)
}
