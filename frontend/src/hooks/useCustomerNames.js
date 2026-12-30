import { useEffect, useState } from 'react'
import { fetchAll } from '../api/fetchAll'

// Admin only: find a customer's name by wallet ID or user ID.
export function useCustomerNames() {
  const [names, setNames] = useState({ byWallet: {}, byUser: {} })

  useEffect(() => {
    fetchAll('/customers/')
      .then((list) => setNames({
        byWallet: Object.fromEntries(list.map((c) => [c.wallet_id, c.name])),
        byUser: Object.fromEntries(list.map((c) => [c.id, c.name])),
      }))
      .catch(() => {}) // the pages still work without names
  }, [])

  return names
}
