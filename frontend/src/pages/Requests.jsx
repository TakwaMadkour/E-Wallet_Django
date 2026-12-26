import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { formatDate, formatMoney } from '../utils'
import './Reports.css'

const messageOf = (err) => {
  if (err.code === 'VALIDATION_ERROR') return Object.values(err.data).flat().join(' ')
  return err.status ? err.message : 'Cannot reach the server.'
}
const EMPTY = { operation: 'deposit', amount: '', phone: '' }

export default function Requests() {
  const { user } = useAuth()
  const [form, setForm] = useState(EMPTY)
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [confirming, setConfirming] = useState(null) // { item, fee }
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)
  const attempt = useRef(null)

  const load = useCallback(() => {
    api(`/intents/mine/?page=${page}`)
      .then(setData)
      .catch((err) => setError(messageOf(err)))
  }, [page])

  useEffect(load, [load])

  async function run(action) {
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      await action()
    } catch (err) {
      setError(messageOf(err))
    } finally {
      setBusy(false)
    }
  }

  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  function create(e) {
    e.preventDefault()
    const amount = form.amount.trim()
    if (!/^\d+(\.\d{1,2})?$/.test(amount) || Number(amount) <= 0) {
      return setError('Enter an amount above 0 with at most two decimals.')
    }
    const transfer = form.operation === 'transfer'
    if (transfer && !form.phone.trim()) return setError("Enter the receiver's phone number.")

    run(async () => {
      const body = { wallet_id: user.wallet_id, operation: form.operation, amount }
      if (transfer) {
        const found = await api(`/wallets/lookup/?phone=${encodeURIComponent(form.phone.trim())}`)
        body.counterparty_wallet_id = found.wallet_id
      }
      // Retrying the same request keeps the same key, so it is saved only once.
      const signature = JSON.stringify(body)
      if (attempt.current?.signature !== signature) {
        attempt.current = { signature, key: crypto.randomUUID() }
      }
      await api('/intents/', {
        method: 'POST', body, headers: { 'Idempotency-Key': attempt.current.key },
      })
      attempt.current = null
      setForm(EMPTY)
      setSuccess('Request saved. No money has moved.')
      if (page === 1) load()
      else setPage(1)
    })
  }

  function review(item) {
    run(async () => {
      let fee = null
      if (item.operation === 'transfer') {
        const quote = await api(`/wallets/${user.wallet_id}/transfer/quote/`, {
          method: 'POST',
          body: { to_wallet_id: item.counterparty_wallet_id, amount: item.amount },
        })
        fee = quote.fee
      }
      setConfirming({ item, fee })
    })
  }

  function act(item, action, message) {
    run(async () => {
      await api(`/intents/${item.id}/${action}/`, { method: 'POST' })
      setConfirming(null)
      setSuccess(message)
      load()
    })
  }

  return (
    <main className="dashboard">
      <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>
      <h1 className="welcome-title">Transaction requests</h1>
      <p>A request moves no money until you choose <strong>Make Real Transaction</strong>.</p>
      {error && <p className="report-error" role="alert">{error}</p>}
      {success && <p role="status">{success}</p>}

      <form className="panel profile-form request-form" onSubmit={create} noValidate>
        <h2 className="panel-title">New request</h2>
        <label>
          Operation
          <select name="operation" value={form.operation} onChange={change}>
            <option value="deposit">Deposit</option>
            <option value="withdrawal">Withdrawal</option>
            <option value="transfer">Transfer</option>
          </select>
        </label>
        <label>
          Amount (EGP)
          <input name="amount" inputMode="decimal" value={form.amount} onChange={change} />
        </label>
        {form.operation === 'transfer' && (
          <label>
            Receiver's phone number
            <input name="phone" type="tel" value={form.phone} onChange={change} />
          </label>
        )}
        <button type="submit" className="save-request" disabled={busy}>Save Request</button>
      </form>

      <section className="panel request-list">
        <h2 className="panel-title">My requests</h2>
        {!data && !error && <p>Loading…</p>}
        {data?.results.length === 0 && <p>No requests yet.</p>}
        {data?.results.map((item) => (
          <article key={item.id} className="note">
            <div>
              <div className="request-head">
                <strong>{item.operation} • {formatMoney(item.amount)} EGP</strong>
                <span className={`request-status ${item.state}`}>{item.state}</span>
              </div>
              {item.counterparty_name && <p>To {item.counterparty_name}</p>}
              <small>Request No. {item.id} · Created {formatDate(item.created_at)}</small>
              {confirming?.item.id === item.id && (
                <p role="alert">
                  This will move real money
                  {confirming.fee !== null && `, plus a ${formatMoney(confirming.fee)} EGP fee`}.
                  Continue?
                </p>
              )}
            </div>
            {item.state === 'pending' && (
              <div className="note-actions">
                {confirming?.item.id === item.id ? (
                  <>
                    <button type="button" className="btn-outline" disabled={busy}
                      onClick={() => setConfirming(null)}>Back</button>
                    <button type="button" className="btn-outline" disabled={busy}
                      onClick={() => act(item, 'execute', 'The transaction was completed.')}>
                      Confirm
                    </button>
                  </>
                ) : (
                  <>
                    <button type="button" className="btn-outline" disabled={busy}
                      onClick={() => act(item, 'cancel', 'Request cancelled.')}>Cancel Request</button>
                    <button type="button" className="btn-outline" disabled={busy}
                      onClick={() => review(item)}>Make Real Transaction</button>
                  </>
                )}
              </div>
            )}
          </article>
        ))}
        {data && (
          <div className="report-bar">
            <button type="button" className="btn-outline" disabled={!data.previous}
              onClick={() => setPage(page - 1)}>Previous</button>
            <span>Page {page}</span>
            <button type="button" className="btn-outline" disabled={!data.next}
              onClick={() => setPage(page + 1)}>Next</button>
          </div>
        )}
      </section>
    </main>
  )
}
