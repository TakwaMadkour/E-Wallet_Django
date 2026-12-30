import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { errorMessage } from '../utils'

// Loads one page of a Django list. "path" may already contain filters.
export function usePaginated(path, pageSize = 20) {
  const [position, setPosition] = useState({ path, page: 1 })
  const [result, setResult] = useState({ path: null, data: null, error: '' })
  const [version, setVersion] = useState(0)

  // New filters start again from page 1.
  if (position.path !== path) setPosition({ path, page: 1 })
  const page = position.path === path ? position.page : 1
  const setPage = useCallback((next) => setPosition({ path, page: next }), [path])
  const reload = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    let cancelled = false // ignore replies that arrive too late
    const separator = path.includes('?') ? '&' : '?'
    api(`${path}${separator}page=${page}&page_size=${pageSize}`)
      .then((data) => !cancelled && setResult({ path, data, error: '' }))
      .catch((err) => !cancelled && setResult({ path, data: null, error: errorMessage(err) }))
    return () => { cancelled = true }
  }, [path, page, pageSize, version])

  const current = result.path === path
  return {
    data: current ? result.data : null,
    error: current ? result.error : '',
    page,
    setPage,
    reload,
  }
}
