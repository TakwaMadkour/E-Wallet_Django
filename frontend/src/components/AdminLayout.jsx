import { Link, Outlet } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { initials } from '../utils'
import './AdminLayout.css'

export default function AdminLayout() {
  const { user, logout } = useAuth()

  return (
    <div className="admin-app">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/admin" className="brand">
            <span className="brand-text">
              <span className="brand-name">VaultPay</span>
              <span className="brand-sub">Admin Operations</span>
            </span>
          </Link>
          <div className="topbar-right">
            <div className="admin-chip">
              <span className="avatar">{initials(user.name)}</span>
              <span className="admin-chip-text">
                <span className="admin-chip-name">{user.name}</span>
                <span className="admin-chip-role">Administrator</span>
              </span>
            </div>
            <Link to="/admin/password" className="btn-logout">Change Password</Link>
            <button type="button" className="btn-logout" onClick={logout}>Log Out</button>
          </div>
        </div>
      </header>
      <Outlet />
    </div>
  )
}
