// The server counts in whole cents.
export const format = (cents, currency) => new Intl.NumberFormat('en', { style: 'currency', currency }).format(cents / 100)
