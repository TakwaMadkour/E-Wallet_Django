// All communication with Django goes through this file.
const BASE = '/api/v1'

function storage() {
  return localStorage.getItem('refresh') ? localStorage : sessionStorage
}

export function saveTokens({ access, refresh }, remember) {
  const store = remember === undefined ? storage() : remember ? localStorage : sessionStorage
  store.setItem('access', access)
  store.setItem('refresh', refresh)
}

export function getRefreshToken() {
  return storage().getItem('refresh')
}

export function clearTokens() {
  for (const store of [localStorage, sessionStorage]) {
    store.removeItem('access')
    store.removeItem('refresh')
  }
}

export class ApiError extends Error {
  constructor(status, error) {
    super(error?.message || 'Something went wrong. Please try again.')
    this.status = status
    this.code = error?.code
    this.data = error?.data
  }
}

function send(path, { method = 'GET', body, headers = {}, auth = true }) {
  const token = storage().getItem('access')
  return fetch(BASE + path, {
    method,
    headers: {
      ...(body && { 'Content-Type': 'application/json' }),
      ...(auth && token && { Authorization: `Bearer ${token}` }),
      ...headers,
    },
    body: body && JSON.stringify(body),
  })
}

// Only one refresh at a time, because Django cancels the old refresh token.
let refreshing = null

function refreshTokens() {
  refreshing ??= send('/auth/refresh/', {
    method: 'POST',
    body: { refresh: getRefreshToken() },
    auth: false,
  })
    .then(async (res) => {
      if (res.ok) saveTokens(await res.json())
      else if (res.status === 401) clearTokens()
      return res.ok
    })
    .finally(() => { refreshing = null })
  return refreshing
}

export async function api(path, options = {}) {
  let res = await send(path, options)

  // Access token expired: get a new one and try once more.
  if (res.status === 401 && options.auth !== false && getRefreshToken()) {
    if (await refreshTokens()) res = await send(path, options)
  }

  if (res.status === 204) return null
  if (options.file && res.ok) return res.blob() // for downloads
  const data = await res.json().catch(() => null)
  if (!res.ok) throw new ApiError(res.status, data?.error)
  return data
}
