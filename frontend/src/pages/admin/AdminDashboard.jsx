import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { formatDate } from '../../utils'

const SHORTCUTS = [
  ['customers', 'Customers', 'Review and manage customer accounts.', 'Manage Customers'],
  ['transactions', 'Transactions', 'Inspect wallet transactions and statuses.', 'View Transactions'],
  ['ledger', 'Ledger Entries', 'Review double-entry ledger records.', 'View Ledger'],
  ['policies', 'Policies', 'Manage limits and operational rules.', 'Manage Policies'],
  ['accounting', 'Accounting', 'Open accounting and reconciliation views.', 'Open Accounting'],
  ['audit', 'Audit Logs', 'Trace administrative and system actions.', 'View Audit Logs'],
]

const ACTIVITY = [
  ['Customer accounts', 'Review account statuses and details.'],
  ['Transaction monitoring', 'Inspect wallet transaction records.'],
  ['Ledger & accounting', 'Review ledger entries and accounting records.'],
  ['Policies', 'Manage operational policies and limits.'],
]

export default function AdminDashboard() {
  const { user } = useAuth()
  const [logs, setLogs] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api('/audit-logs/?page_size=5')
      .then((data) => {
        setLogs(data.results)
        setError('')
      })
      .catch((err) => setError(err.status ? err.message : 'Cannot reach the server.'))
  }, [])

  useEffect(load, [load])

  return (
    <main className="page">
      <section className="welcome-row">
        <div>
          <h1 className="welcome-title">Welcome back, {user.name}</h1>
          <p className="welcome-subtitle">
            Central workspace for monitoring customers, transactions, ledger entries, policies,
            accounting, and audit logs.
          </p>
        </div>
        <span className="scope-note">Admin scope • No wallet or money-transfer actions</span>
      </section>

      <div className="section-head">
        <h2 className="section-title">Administration shortcuts</h2>
      </div>
      <div className="shortcuts-grid">
        {SHORTCUTS.map(([path, name, description, cta]) => (
          <Link key={path} to={`/admin/${path}`} className="shortcut-card">
            <span className="shortcut-name">{name}</span>
            <span className="shortcut-desc">{description}</span>
            <span className="shortcut-cta">{cta} →</span>
          </Link>
        ))}
      </div>

      <div className="overview-grid">
        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Administrative activity overview</h2>
          </div>
          <div className="panel-body">
            <div className="activity-list">
              {ACTIVITY.map(([title, detail]) => (
                <div className="activity-item" key={title}>
                  <div><strong>{title}</strong><span>{detail}</span></div>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Recent administrative actions</h2>
          </div>
          {error && (
            <div className="panel-body">
              <p>{error}</p>
              <button type="button" className="alert-btn" onClick={load}>Retry</button>
            </div>
          )}
          {logs?.length === 0 && <div className="panel-body"><p>No actions recorded yet.</p></div>}
          <ul className="actions-list">
            {logs?.map((log) => (
              <li className="action-row" key={log.id}>
                <span className="action-dot" />
                <div className="action-body">
                  <div className="action-title">{log.action.replaceAll('_', ' ')}</div>
                  <div className="action-meta">
                    {log.entity_type} #{log.entity_id} • {formatDate(log.created_at)}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  )
}
