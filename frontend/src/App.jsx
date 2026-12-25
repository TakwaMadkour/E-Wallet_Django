import { Routes, Route, Navigate } from 'react-router-dom'
import ProtectedRoute from './components/ProtectedRoute'
import CustomerLayout from './components/CustomerLayout'
import Login from './pages/Login'
import Register from './pages/Register'
import Home from './pages/Home'
import Dashboard from './pages/Dashboard'
import MoneyPage from './pages/MoneyPage'
import Transfer from './pages/Transfer'
import History from './pages/History'
import Statement from './pages/Statement'
import Notifications from './pages/Notifications'
import Profile from './pages/Profile'
import ChangePassword from './pages/ChangePassword'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/" element={<ProtectedRoute><Home /></ProtectedRoute>} />

      <Route element={<ProtectedRoute role="customer"><CustomerLayout /></ProtectedRoute>}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/deposit" element={<MoneyPage key="deposit" type="deposit" />} />
        <Route path="/withdraw" element={<MoneyPage key="withdraw" type="withdraw" />} />
        <Route path="/transfer" element={<Transfer />} />
        <Route path="/transactions" element={<History />} />
        <Route path="/statement" element={<Statement />} />
        <Route path="/notifications" element={<Notifications />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/profile/password" element={<ChangePassword />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
