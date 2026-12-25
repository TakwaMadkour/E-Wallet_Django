import { createContext, useContext, useEffect, useState } from 'react'
import { api, saveTokens, clearTokens, getRefreshToken } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(() => Boolean(getRefreshToken()))

  // On page reload, ask Django who is logged in.
  useEffect(() => {
    if (!getRefreshToken()) return
    api('/users/me/')
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setLoading(false))
  }, [])

  async function login(identifier, password, remember) {
    const data = await api('/auth/login/', {
      method: 'POST',
      body: { identifier, password },
      auth: false,
    })
    clearTokens()
    saveTokens(data, remember)
    setUser(data.user)
  }

  async function logout() {
    try {
      await api('/auth/logout/', {
        method: 'POST',
        body: { refresh: getRefreshToken() },
        auth: false,
      })
    } catch {
      // Log out on this device even if the server call fails.
    }
    clearTokens()
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, setUser, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
