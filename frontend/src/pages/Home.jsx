import { Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

// Sends customers to their dashboard. Admin pages come later.
export default function Home() {
  const { user, logout } = useAuth()

  if (user.role === 'customer') return <Navigate to="/dashboard" replace />

  return (
    <main style={{ padding: 24 }}>
      <h1>Welcome, {user.name}</h1>
      <p>The admin dashboard is coming later.</p>
      <button onClick={logout}>Log out</button>
    </main>
  )
}
