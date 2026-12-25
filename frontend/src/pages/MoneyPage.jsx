import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { formatDate, formatMoney } from '../utils'
import './MoneyPage.css'

const CONTENT = {
  deposit: {
    title: 'Deposit to wallet',
    subtitle: 'Add simulated EGP funds to your wallet.',
    confirm: 'Confirm & Deposit',
    done: 'Deposit successful',
    button: 'btn-primary',
  },
  withdraw: {
    title: 'Withdraw from wallet',
    subtitle: 'Move EGP funds out of your wallet.',
    confirm: 'Confirm & Withdraw',
    done: 'Withdrawal successful',
    button: 'btn-danger',
  },
}

// One component for both pages. "type" is 'deposit' or 'withdraw'.
export default function MoneyPage({ type }) {
  const { user } = useAuth()
  const text = CONTENT[type]
  const [amount, setAmount] = useState('')
  const [step, setStep] = useState('form') // form -> confirm -> done
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [result, setResult] = useState(null)
  const attempt = useRef(null)

  function handleReview(e) {
    e.preventDefault()
    const value = amount.trim()
    if (!/^\d+(\.\d{1,2})?$/.test(value) || Number(value) <= 0) {
      setError('Enter an amount above 0 with at most two decimals.')
      return
    }
    setError('')
    // Same amount after a failed try = same key, so money can't move twice.
    if (attempt.current?.amount !== value) {
      attempt.current = { amount: value, key: crypto.randomUUID() }
    }
    setStep('confirm')
  }

  async function handleConfirm() {
    setSending(true)
    setError('')
    try {
      const data = await api(`/wallets/${user.wallet_id}/${type}/`, {
        method: 'POST',
        headers: { 'Idempotency-Key': attempt.current.key },
        body: { amount: attempt.current.amount },
      })
      setResult(data)
      setStep('done')
    } catch (err) {
      setError(err.status
        ? err.message
        : 'Connection problem. Press confirm again: you will not be charged twice.')
    } finally {
      setSending(false)
    }
  }

  function startAgain() {
    attempt.current = null
    setAmount('')
    setResult(null)
    setStep('form')
  }

  return (
    <div className="money-page">
      <main className="page">
        <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>

        {step === 'form' && (
          <section className="card">
            <div className="card-header">
              <h1 className="card-title">{text.title}</h1>
              <p className="card-subtitle">{text.subtitle}</p>
            </div>
            <form onSubmit={handleReview} noValidate>
              <div className={`field ${error ? 'has-error' : ''}`}>
                <label htmlFor="amount">Amount</label>
                <div className="amount-input-wrap">
                  <span className="currency-prefix">EGP</span>
                  <input id="amount" inputMode="decimal" autoComplete="off" placeholder="250.00"
                    value={amount} onChange={(e) => { setAmount(e.target.value); setError('') }} />
                </div>
                <div className="field-hint">Maximum two decimal places.</div>
                {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}
                <div className="quick-amounts">
                  {[100, 500, 1000, 5000].map((value) => (
                    <button key={value} type="button" className="chip"
                      onClick={() => { setAmount(String(value)); setError('') }}>
                      {value.toLocaleString('en-US')} EGP
                    </button>
                  ))}
                </div>
              </div>
              <div className="actions">
                <button type="submit" className={`btn ${text.button}`}>Continue</button>
              </div>
            </form>
          </section>
        )}

        {step === 'confirm' && (
          <section className="card">
            <h1 className="card-title">Please confirm</h1>
            <dl className="confirm-summary">
              <div className="confirm-row">
                <dt>Amount</dt>
                <dd>{formatMoney(attempt.current.amount)} EGP</dd>
              </div>
              <div className="confirm-row">
                <dt>Wallet ID</dt>
                <dd>{user.wallet_id}</dd>
              </div>
            </dl>
            {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}
            <div className="confirm-actions">
              <button type="button" className="btn btn-secondary" disabled={sending}
                onClick={() => { setError(''); setStep('form') }}>
                Edit Amount
              </button>
              <button type="button" className={`btn ${text.button}`} disabled={sending}
                onClick={handleConfirm}>
                {sending ? 'Processing…' : text.confirm}
              </button>
            </div>
          </section>
        )}

        {step === 'done' && (
          <section className="card" role="status">
            <h1 className="success-title">{text.done}</h1>
            <dl className="receipt">
              <div className="receipt-row">
                <dt>Amount</dt>
                <dd>{formatMoney(result.transaction.amount)} EGP</dd>
              </div>
              <div className="receipt-row">
                <dt>Transaction ID</dt>
                <dd>{result.transaction.id}</dd>
              </div>
              <div className="receipt-row">
                <dt>Date</dt>
                <dd>{formatDate(result.transaction.created_at)}</dd>
              </div>
            </dl>
            <div className="success-actions">
              <button type="button" className="btn btn-secondary" onClick={startAgain}>Make Another</button>
              <Link to="/dashboard" className="btn btn-primary">Back to Dashboard</Link>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
