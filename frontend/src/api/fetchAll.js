import { api } from './client'

// Reads every page of a Django list.
export async function fetchAll(path) {
  const items = []
  for (let page = 1; ; page += 1) {
    const data = await api(`${path}?page=${page}&page_size=100`)
    items.push(...data.results)
    if (!data.next) return items
  }
}
