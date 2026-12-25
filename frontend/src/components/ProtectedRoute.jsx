import { Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

// Shows the page only to logged-in users (optionally of one role).
export default function ProtectedRoute({ role, children }) {
  const { user, loading } = useAuth()

  if (loading) return <p>Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  if (role && user.role !== role) return <Navigate to="/" replace />
  return children
}
