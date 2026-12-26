import { Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

// Sends each role to its own dashboard.
export default function Home() {
  const { user } = useAuth()
  return <Navigate to={user.role === 'admin' ? '/admin' : '/dashboard'} replace />
}
