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
