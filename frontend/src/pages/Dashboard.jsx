import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import BalanceCard from '../components/BalanceCard'
import TransactionTable from '../components/TransactionTable'
import { initials } from '../utils'

const ACTIONS = [
  { to: '/deposit', label: 'Deposit', icon: '↓' },
  { to: '/withdraw', label: 'Withdraw', icon: '↑' },
  { to: '/transfer', label: 'Transfer', icon: '⇄' },
  { to: '/requests', label: 'Requests', icon: '⏱' },
  { to: '/statement', label: 'View Statement', icon: '≡' },
]

export default function Dashboard() {
  const { user } = useAuth()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api(`/wallets/${user.wallet_id}/history/?page_size=5`)
      .then((history) => {
        setData({ entries: history.results })
        setError('')
      })
      .catch((err) => setError(err.status ? err.message : 'Cannot reach the server.'))
  }, [user.wallet_id])

  useEffect(load, [load])

  return (
    <main className="dashboard">
      <section className="welcome-row">
        <div>
          <h1 className="welcome-title">Welcome back, {user.name.split(' ')[0]}</h1>
          <p className="welcome-subtitle">Here is an overview of your VaultPay wallet.</p>
        </div>
      </section>

      {error && (
        <div className="alert alert-error is-visible" role="alert">
          <span>{error}</span>
          <button type="button" className="alert-btn" onClick={load}>Retry</button>
        </div>
      )}
      {!data && !error && <p>Loading…</p>}

      {data && (
        <>
          <section className="overview-grid">
            <BalanceCard />

            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">Quick actions</h2>
              </div>
              <div className="quick-actions">
                {ACTIONS.map((action) => (
                  <Link key={action.to} to={action.to} className="quick-action">
                    <span className="quick-action-icon">{action.icon}</span>
                    {action.label}
                  </Link>
                ))}
              </div>
            </section>
          </section>

          <section className="panel transactions-panel">
            <div className="transactions-head">
              <h2 className="panel-title">Recent transactions</h2>
              <Link to="/transactions" className="panel-link">View All Transactions</Link>
            </div>

            {data.entries.length === 0 ? (
              <div className="empty-state">
                <h3 className="empty-title">No transactions yet</h3>
                <p className="empty-text">Make your first deposit to start tracking your money here.</p>
                <Link to="/deposit" className="empty-cta">Make your first deposit</Link>
              </div>
            ) : (
              <TransactionTable entries={data.entries} />
            )}
          </section>

          <section className="panel profile-summary">
            <div className="profile-summary-left">
              <div className="profile-avatar-lg">{initials(user.name)}</div>
              <div>
                <div className="profile-summary-name">{user.name}</div>
                <div className="profile-summary-meta">{user.email} • {user.phone}</div>
              </div>
            </div>
            <Link to="/profile" className="btn-outline">View Profile</Link>
          </section>
        </>
      )}
    </main>
  )
}
