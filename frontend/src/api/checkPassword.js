import { api } from './client'

// The login endpoint is used only to check the password.
export async function checkPassword(email, password) {
  const check = await api('/auth/login/', {
    method: 'POST',
    body: { identifier: email, password },
    auth: false,
  })
  // We don't need the extra token it created, so cancel it.
  api('/auth/logout/', { method: 'POST', body: { refresh: check.refresh }, auth: false })
    .catch(() => {})
}
