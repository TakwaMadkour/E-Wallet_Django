const money = new Intl.NumberFormat('en-EG', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const date = new Intl.DateTimeFormat('en-EG', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'Africa/Cairo',
})

export const formatMoney = (value) => money.format(Number(value))
export const formatDate = (value) => date.format(new Date(value))
export const initials = (name) =>
  name.split(' ').filter(Boolean).slice(0, 2).map((part) => part[0].toUpperCase()).join('')

// Turns any API error into text for the user.
export function errorMessage(err) {
  if (err.code === 'VALIDATION_ERROR') return Object.values(err.data).flat().join(' ')
  return err.status ? err.message : 'Cannot reach the server.'
}

// Removes database IDs from text written by Django.
// "names" (admin only) turns wallet numbers into owner names.
export function cleanText(text, names = {}) {
  const owner = (id) => names[id] ?? 'a customer'
  return String(text ?? '')
    .replace(/from wallet (\d+) to (\d+)/i, (_, from, to) => `from ${owner(from)} to ${owner(to)}`)
    .replace(/\bwallet #?(\d+)/gi, (_, id) => (names[id] ? `${names[id]}’s wallet` : 'wallet'))
    .replace(/\btransaction #?\d+/gi, 'transaction')
    .replace(/ via API$/, '')
}

// Customers see the other person's masked name, sent by Django.
export function describe(entry, names) {
  const other = entry.counterparty_name
  if (!names && other) {
    const incoming = entry.amount_minor > 0
    if (entry.transaction_type === 'reversal') {
      return incoming ? `Reversal: returned by ${other}` : `Reversal: returned to ${other}`
    }
    return incoming ? `Transfer from ${other}` : `Transfer to ${other}`
  }
  if (!names && entry.transaction_type === 'transfer') {
    return entry.amount_minor > 0 ? 'Transfer received' : 'Transfer sent'
  }
  return cleanText(entry.description || entry.transaction_type, names)
}
