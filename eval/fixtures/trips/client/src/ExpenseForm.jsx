export default function ExpenseForm({ members, onAdd }) {
  async function submit(event) {
    event.preventDefault()
    const form = event.target
    const fields = new FormData(form)
    const saved = await onAdd({
      title: fields.get('title').trim(),
      paidBy: fields.get('paidBy'),
      amount: Number(fields.get('amount')),
    })
    if (saved) form.reset()
  }

  return (
    <form onSubmit={submit}>
      <label>What for? <input name="title" required maxLength={200} /></label>
      <label>Amount, such as 12.50 <input name="amount" type="number" min="0.01" step="0.01" required /></label>
      <label>
        Paid by
        <select name="paidBy">
          {members.map((member) => <option key={member}>{member}</option>)}
        </select>
      </label>
      <button>Add expense</button>
    </form>
  )
}
