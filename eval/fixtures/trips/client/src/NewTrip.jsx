import { useState } from 'react'
import { addTrip } from './api.js'

export default function NewTrip({ onCreated }) {
  const [error, setError] = useState(null)

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.target)
    const name = form.get('name').trim()
    const members = form.get('members').split(',').map((member) => member.trim()).filter(Boolean)
    try {
      const { id } = await addTrip({ name, currency: form.get('currency').trim().toUpperCase(), members })
      onCreated({ id, name })
    } catch (problem) {
      setError(problem.message)
    }
  }

  return (
    <form onSubmit={submit}>
      <label>Name <input name="name" required maxLength={200} /></label>
      <label>Currency <input name="currency" required defaultValue="EUR" maxLength={3} /></label>
      <label>Members, separated by commas <input name="members" required /></label>
      {error && <p role="alert">{error}</p>}
      <button>Create trip</button>
    </form>
  )
}
