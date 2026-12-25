import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { initials } from '../utils'
import './CustomerLayout.css'

// The header shared by all customer pages. <Outlet /> is the current page.
export default function CustomerLayout() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const [unread, setUnread] = useState(0)

  // Check for unread notifications every time the page changes.
  useEffect(() => {
    api('/notifications/?unread=true&page_size=1')
      .then((data) => setUnread(data.unread_count))
      .catch(() => {})
  }, [pathname])

  return (
    <div className="customer-app">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/dashboard" className="brand">
            <span className="brand-name">VaultPay</span>
          </Link>

          <div className="topbar-actions">
            <Link to="/notifications" className="icon-btn" aria-label={`Notifications, ${unread} unread`}>
              🔔
              {unread > 0 && <span className="badge">{unread}</span>}
            </Link>
            <Link to="/profile" className="profile-chip">
              <span className="avatar">{initials(user.name)}</span>
              <span className="profile-chip-text">
                <span className="profile-chip-name">{user.name}</span>
                <span className="profile-chip-role">Customer</span>
              </span>
            </Link>
            <button type="button" className="btn-outline logout" onClick={logout}>Log out</button>
          </div>
        </div>
      </header>

      <Outlet context={{ setUnread }} />
    </div>
  )
}
