// Works out who owes whom. All amounts are whole cents.

// Divides an amount so that the parts add up to it. The first members pay the cents that are left over.
export function split(amount, members) {
  const share = Math.floor(amount / members.length)
  const rest = amount - share * members.length
  return new Map(members.map((member, index) => [member, share + (index < rest ? 1 : 0)]))
}

// What each member has paid minus what each one has used. The balances add up to 0.
export function balances(expenses, members) {
  const result = new Map(members.map((member) => [member, 0]))
  for (const { paidBy, amount } of expenses) {
    result.set(paidBy, result.get(paidBy) + amount)
    for (const [member, part] of split(amount, members)) result.set(member, result.get(member) - part)
  }
  return result
}

// Few payments that bring every balance to 0: whoever owes most pays whoever gets most.
export function payments(expenses, members) {
  const open = [...balances(expenses, members)].map(([member, balance]) => ({ member, balance }))
  const result = []
  for (;;) {
    open.sort((a, b) => a.balance - b.balance)
    const [debtor, creditor] = [open[0], open.at(-1)]
    if (debtor.balance === 0) return result
    const amount = Math.min(-debtor.balance, creditor.balance)
    result.push({ from: debtor.member, to: creditor.member, amount })
    debtor.balance += amount
    creditor.balance -= amount
  }
}

// The median, because one expensive flight would distort the average. Null without expenses.
export function typicalAmount(expenses) {
  if (expenses.length === 0) return null
  const amounts = expenses.map((expense) => expense.amount).sort()
  const middle = Math.floor(amounts.length / 2)
  return amounts.length % 2 ? amounts[middle] : Math.round((amounts[middle - 1] + amounts[middle]) / 2)
}
