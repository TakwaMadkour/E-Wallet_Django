import { downloadFile } from '../../api/download'
import Pagination from '../../components/Pagination'
import { useCustomerNames } from '../../hooks/useCustomerNames'
import { fetchAll } from '../../api/fetchAll'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { formatDate, formatMoney, errorMessage, cleanText } from '../../utils'
import './Records.css'
import './Customers.css' // for the confirmation window

const PAGE_SIZE = 20
const EMPTY = { search: '', type: '', start: '', end: '', min: '', max: '' }
const cairoDay = new Intl.DateTimeFormat('en-CA', { timeZone: 'Africa/Cairo' })

function matches(t, filters, names) {
  const text = [cleanText(t.description, names), names[t.from_wallet_id], names[t.to_wallet_id]]
    .join(' ').toLowerCase()
  const day = cairoDay.format(new Date(t.created_at))
  const amount = Number(t.amount)
  return (
    text.includes(filters.search.trim().toLowerCase()) &&
    (!filters.type || t.transaction_type === filters.type) &&
    (!filters.start || day >= filters.start) &&
    (!filters.end || day <= filters.end) &&
    (!filters.min || amount >= Number(filters.min)) &&
    (!filters.max || amount <= Number(filters.max))
  )
}

function ReverseModal({ transaction, onClose, onDone }) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const attempt = useRef(null)

  async function confirm() {
    const text = reason.trim()
    if (!text) return setError('Please provide a reason for the reversal.')
    // A retry with the same reason keeps the same key, so it can't post twice.
    if (attempt.current?.reason !== text) {
      attempt.current = { reason: text, key: crypto.randomUUID() }
    }
    setBusy(true)
    setError('')
    try {
      await api(`/transactions/${transaction.id}/reverse/`, {
        method: 'POST',
        headers: { 'Idempotency-Key': attempt.current.key },
        body: { reason: text },
      })
      onDone('The transaction was reversed.')
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <div className="customers-page">
      <div className="modal-backdrop is-visible" role="dialog" aria-modal="true">
        <div className="modal">
          <div className="modal-head">
            <div>
              <h2 className="modal-title">Reverse transaction</h2>
              <p className="modal-desc">
                A new offsetting transaction is created. The original is not deleted, and this
                cannot be undone.
              </p>
            </div>
          </div>
          <div className="modal-body">
            <div className="target-summary">
              <strong>{transaction.transaction_type}</strong>{' '}
              <span>{formatMoney(transaction.amount)} EGP • {formatDate(transaction.created_at)}</span>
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
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={onClose}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={confirm}>
              {busy ? 'Reversing…' : 'Confirm Reversal'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Transactions() {
  const names = useCustomerNames().byWallet
  const [all, setAll] = useState(null) // every transaction
  const [version, setVersion] = useState(0)
  const [filters, setFilters] = useState(EMPTY)
  const [page, setPage] = useState(1)
  const [loadError, setLoadError] = useState('')

  useEffect(() => {
    fetchAll('/transactions/')
      .then((list) => {
        setAll(list)
        setLoadError('')
      })
      .catch((err) => setLoadError(errorMessage(err)))
  }, [version])

  // Filtering happens in the browser.
  const found = (all ?? []).filter((t) => matches(t, filters, names))
  const data = all && {
    count: found.length,
    results: found.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE),
    previous: page > 1,
    next: page * PAGE_SIZE < found.length,
  }

  const change = (e) => {
    setFilters({ ...filters, [e.target.name]: e.target.value })
    setPage(1)
  }
  const input = (name, label, props) => (
    <label>
      {label}
      <input name={name} value={filters[name]} onChange={change} {...props} />
    </label>
  )
  const [downloadError, setError] = useState('')
  const error = loadError || downloadError
  const [success, setSuccess] = useState('')
  const [selected, setSelected] = useState(null)

  async function exportCsv() {
    try {
      await downloadFile('/transactions/export/', 'transactions_report.csv')
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  function done(message) {
    setSelected(null)
    setSuccess(message)
    setPage(1) // the reversal is the newest transaction
    setVersion(version + 1)
  }

  return (
    <div className="records-page">
      <main className="page">
        <Link to="/admin">← Back to overview</Link>
        <section className="page-header">
          <h1 className="page-title">Transaction management</h1>
          <button type="button" className="btn btn-secondary-emerald" onClick={exportCsv}>Export CSV</button>
        </section>

        {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}
        {success && <p role="status">{success}</p>}

        <form className="filter-bar" onSubmit={(e) => e.preventDefault()}>
          {input('search', 'Search', { placeholder: 'Name or description' })}
          <label>
            Type
            <select name="type" value={filters.type} onChange={change}>
              <option value="">All</option>
              <option value="deposit">Deposit</option>
              <option value="withdrawal">Withdrawal</option>
              <option value="transfer">Transfer</option>
              <option value="reversal">Reversal</option>
            </select>
          </label>
          {input('start', 'From date', { type: 'date' })}
          {input('end', 'To date', { type: 'date' })}
          {input('min', 'Min amount', { type: 'number', min: 0, step: '0.01' })}
          {input('max', 'Max amount', { type: 'number', min: 0, step: '0.01' })}
          <button type="button" className="action-btn"
            onClick={() => { setFilters(EMPTY); setPage(1) }}>Clear</button>
        </form>

        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Platform transactions</h2>
          </div>
          {!data && !error && <p style={{ padding: 16 }}>Loading…</p>}
          {data?.results.length === 0 && <p style={{ padding: 16 }}>No matching transactions.</p>}

          {data?.results.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Type</th>
                    <th>From</th>
                    <th>To</th>
                    <th className="align-right">Amount</th>
                    <th>Status</th>
                    <th>Workflow state</th>
                    <th>Description</th>
                    <th>Created (Cairo)</th>
                    <th className="align-right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((t) => (
                    <tr key={t.id}>
                      <td><span className={`type-pill ${t.transaction_type}`}>{t.transaction_type}</span></td>
                      <td>{names[t.from_wallet_id] ?? '—'}</td>
                      <td>{names[t.to_wallet_id] ?? '—'}</td>
                      <td className="align-right">{formatMoney(t.amount)} EGP</td>
                      <td>{t.status}</td>
                      <td>{t.workflow_state ?? '—'}</td>
                      <td>{cleanText(t.description, names) || '—'}</td>
                      <td>{formatDate(t.created_at)}</td>
                      <td className="align-right">
                        {t.transaction_type !== 'reversal' && t.workflow_state !== 'reversed' && (
                          <button type="button" className="action-btn"
                            onClick={() => { setSelected(t); setSuccess('') }}>
                            Reverse
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {data && <Pagination admin data={data} page={page} onChange={setPage} />}
        </section>
      </main>

      {selected && (
        <ReverseModal transaction={selected} onClose={() => setSelected(null)} onDone={done} />
      )}
    </div>
  )
}
