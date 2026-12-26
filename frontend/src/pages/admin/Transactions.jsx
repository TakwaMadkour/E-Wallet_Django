import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { formatDate, formatMoney } from '../../utils'
import './Records.css'
import './Customers.css' // for the confirmation window

const messageOf = (err) => (err.status ? err.message : 'Cannot reach the server.')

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
      onDone(`Transaction ${transaction.id} was reversed.`)
    } catch (err) {
      setError(messageOf(err))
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
              <strong>Transaction {transaction.id}</strong>{' '}
              <span>{transaction.transaction_type} • {formatMoney(transaction.amount)} EGP</span>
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
  const [query, setQuery] = useState({ page: 1 })
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    let cancelled = false
    api(`/transactions/?page=${query.page}`)
      .then((result) => {
        if (cancelled) return
        setData(result)
        setError('')
      })
      .catch((err) => !cancelled && setError(messageOf(err)))
    return () => { cancelled = true }
  }, [query])

  async function exportCsv() {
    try {
      const blob = await api('/transactions/export/', { file: true })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = 'transactions_report.csv'
      link.click()
      URL.revokeObjectURL(link.href)
    } catch (err) {
      setError(messageOf(err))
    }
  }

  function done(message) {
    setSelected(null)
    setSuccess(message)
    setQuery({ page: 1 }) // the reversal is the newest transaction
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

        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Platform transactions</h2>
          </div>
          {!data && !error && <p style={{ padding: 16 }}>Loading…</p>}
          {data?.results.length === 0 && <p style={{ padding: 16 }}>No transactions yet.</p>}

          {data?.results.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Type</th>
                    <th>From wallet</th>
                    <th>To wallet</th>
                    <th className="align-right">Amount</th>
                    <th>Status</th>
                    <th>Workflow state</th>
                    <th>Description</th>
                    <th>Reversal of</th>
                    <th>Created (Cairo)</th>
                    <th className="align-right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((t) => (
                    <tr key={t.id}>
                      <td>{t.id}</td>
                      <td><span className={`type-pill ${t.transaction_type}`}>{t.transaction_type}</span></td>
                      <td>{t.from_wallet_id ?? '—'}</td>
                      <td>{t.to_wallet_id ?? '—'}</td>
                      <td className="align-right">{formatMoney(t.amount)} EGP</td>
                      <td>{t.status}</td>
                      <td>{t.workflow_state ?? '—'}</td>
                      <td>{t.description || '—'}</td>
                      <td>{t.reversal_of_id ?? '—'}</td>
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

          {data && (
            <div className="pagination">
              <div className="pagination-info">Page {query.page} • {data.count} total</div>
              <div className="pagination-buttons">
                <button type="button" className="btn-page" disabled={!data.previous}
                  onClick={() => setQuery({ page: query.page - 1 })}>Previous Page</button>
                <button type="button" className="btn-page" disabled={!data.next}
                  onClick={() => setQuery({ page: query.page + 1 })}>Next Page</button>
              </div>
            </div>
          )}
        </section>
      </main>

      {selected && (
        <ReverseModal transaction={selected} onClose={() => setSelected(null)} onDone={done} />
      )}
    </div>
  )
}
