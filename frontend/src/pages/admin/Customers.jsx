import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { formatDate, formatMoney } from '../../utils'
import './Customers.css'

const PAGE_SIZE = 20
const messageOf = (err) => (err.status ? err.message : 'Cannot reach the server.')

function StatusModal({ customer, onClose, onDone }) {
  const next = customer.status === 'active' ? 'inactive' : 'active'
  const verb = next === 'active' ? 'Activate' : 'Deactivate'
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function confirm() {
    if (!reason.trim()) return setError('Please provide a reason for this change.')
    setBusy(true)
    try {
      await api(`/customers/${customer.id}/status/`, {
        method: 'PATCH',
        body: { status: next, reason: reason.trim() },
      })
      onDone(`${customer.name}: account is now ${next}.`)
    } catch (err) {
      setError(messageOf(err))
      setBusy(false)
    }
  }

  return (
    <div className="modal-backdrop is-visible" role="dialog" aria-modal="true">
      <div className="modal">
        <div className="modal-head">
          <div>
            <h2 className="modal-title">{verb} account</h2>
            <p className="modal-desc">The customer is notified and the change is recorded.</p>
          </div>
        </div>
        <div className="modal-body">
          <div className="target-summary">
            <strong>{customer.name}</strong> <span>{customer.email}</span>
          </div>
          <div className={`modal-field ${error ? 'has-error' : ''}`}>
            <label htmlFor="reason">
              <span>Reason</span>
              <span className="char-count">{reason.length} / 500</span>
            </label>
            <textarea id="reason" autoFocus maxLength={500} value={reason}
              onChange={(e) => { setReason(e.target.value); setError('') }} />
            <div className="modal-error">{error}</div>
          </div>
        </div>
        <div className="modal-foot">
          <button type="button" className="btn btn-secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" onClick={confirm} disabled={busy}>
            {busy ? 'Saving…' : verb}
          </button>
        </div>
      </div>
    </div>
  )
}

// The reason is saved in the audit log (newest first), so look for it there.
async function findDeactivation(customerId) {
  for (let page = 1; ; page += 1) {
    const data = await api(`/audit-logs/?page=${page}&page_size=100`)
    const log = data.results.find((entry) =>
      entry.action === 'CUSTOMER_STATUS_CHANGED' &&
      String(entry.entity_id) === String(customerId))
    if (log || !data.next) return log ?? null
  }
}

function ReasonModal({ customer, onClose }) {
  const [log, setLog] = useState(undefined) // undefined = still loading
  const [error, setError] = useState('')

  useEffect(() => {
    findDeactivation(customer.id)
      .then(setLog)
      .catch((err) => setError(messageOf(err)))
  }, [customer.id])

  return (
    <div className="modal-backdrop is-visible" role="dialog" aria-modal="true">
      <div className="modal">
        <div className="modal-head">
          <div>
            <h2 className="modal-title">Why this account is inactive</h2>
            <p className="modal-desc">{customer.name} • {customer.email}</p>
          </div>
        </div>
        <div className="modal-body">
          {error && <p role="alert">{error}</p>}
          {!error && log === undefined && <p>Loading…</p>}
          {log === null && <p>No reason was recorded for this account.</p>}
          {log && (
            <div className="target-summary">
              <strong>{log.reason}</strong>
              <div>Deactivated on {formatDate(log.created_at)}</div>
            </div>
          )}
        </div>
        <div className="modal-foot">
          <button type="button" className="btn btn-secondary" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}

export default function Customers() {
  const [input, setInput] = useState('')
  const [query, setQuery] = useState({ search: '', page: 1 })
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [selected, setSelected] = useState(null)
  const [viewing, setViewing] = useState(null) // customer whose reason is shown

  // A new query object (even with the same values) reloads the list.
  useEffect(() => {
    let cancelled = false
    const params = new URLSearchParams({ page: query.page, page_size: PAGE_SIZE })
    if (query.search) params.set('search', query.search)
    api(`/customers/?${params}`)
      .then((result) => {
        if (cancelled) return
        setData(result)
        setError('')
      })
      .catch((err) => !cancelled && setError(messageOf(err)))
    return () => { cancelled = true }
  }, [query])

  function search(e) {
    e.preventDefault()
    setSuccess('')
    setQuery({ search: input.trim(), page: 1 })
  }

  function done(message) {
    setSelected(null)
    setSuccess(message)
    setQuery({ ...query })
  }

  return (
    <div className="customers-page">
      <main className="page">
        <Link to="/admin" className="panel-meta">← Back to overview</Link>
        <section className="page-header">
          <div>
            <h1 className="page-title">Customer management</h1>
            <p className="page-subtitle">Search, inspect, activate, and deactivate customer accounts.</p>
          </div>
        </section>

        <form className="search-bar" onSubmit={search}>
          <div className="search-input-wrap">
            <input type="search" placeholder="Search by name, email, or phone…"
              aria-label="Search customers" value={input} onChange={(e) => setInput(e.target.value)} />
          </div>
          <div className="search-actions">
            <button type="submit" className="btn btn-primary">Search</button>
            <button type="button" className="btn btn-secondary"
              onClick={() => { setInput(''); setQuery({ search: '', page: 1 }) }}>
              Clear Search
            </button>
          </div>
        </form>

        {error && <div className="alert alert-error is-visible" role="alert">{error}</div>}
        {success && <div className="alert alert-success is-visible" role="status">{success}</div>}

        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Customers</h2>
            {data && <span className="panel-meta">{data.count} total</span>}
          </div>

          {!data && !error && <p style={{ padding: 16 }}>Loading…</p>}
          {data?.results.length === 0 && (
            <div className="empty-state"><h3 className="empty-title">No customers found</h3></div>
          )}

          {data?.results.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Customer</th>
                    <th>Contact</th>
                    <th>Status</th>
                    <th>Wallet ID</th>
                    <th className="align-right">Wallet balance</th>
                    <th>Registered</th>
                    <th className="align-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <div className="cust-name">{c.name}</div>
                        <div className="cust-sub mono">{c.id}</div>
                      </td>
                      <td>
                        <div className="cust-sub">{c.email}</div>
                        <div className="cust-sub">{c.phone}</div>
                      </td>
                      <td><span className={`status-badge ${c.status}`}>{c.status}</span></td>
                      <td className="mono">{c.wallet_id ?? '—'}</td>
                      <td className="align-right">
                        {c.balance == null ? '—' : `${formatMoney(c.balance)} EGP`}
                      </td>
                      <td className="date-cell">{formatDate(c.created_at)}</td>
                      <td>
                        <div className="row-actions">
                          {c.wallet_id && (
                            <Link to={`/admin/customers/${c.wallet_id}`} className="action-btn">
                              Activity
                            </Link>
                          )}
                          {c.status === 'inactive' && (
                            <button type="button" className="action-btn" onClick={() => setViewing(c)}>
                              View Reason
                            </button>
                          )}
                          <button type="button"
                            className={`action-btn ${c.status === 'active' ? 'deactivate' : ''}`}
                            onClick={() => { setSelected(c); setSuccess('') }}>
                            {c.status === 'active' ? 'Deactivate' : 'Activate'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {data && (
            <div className="pagination">
              <div className="pagination-info">Page {query.page}</div>
              <div className="pagination-buttons">
                <button type="button" className="btn-page" disabled={!data.previous}
                  onClick={() => setQuery({ ...query, page: query.page - 1 })}>Previous Page</button>
                <button type="button" className="btn-page" disabled={!data.next}
                  onClick={() => setQuery({ ...query, page: query.page + 1 })}>Next Page</button>
              </div>
            </div>
          )}
        </section>
      </main>

      {viewing && <ReasonModal customer={viewing} onClose={() => setViewing(null)} />}
      {selected && <StatusModal customer={selected} onClose={() => setSelected(null)} onDone={done} />}
    </div>
  )
}
