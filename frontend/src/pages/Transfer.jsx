import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { formatDate, formatMoney } from '../utils'
import './MoneyPage.css'

const errorStyle = { color: '#c62828' }
const messageOf = (err) => (err.status ? err.message : 'Cannot reach the server.')

export default function Transfer() {
  const { user } = useAuth()
  const [step, setStep] = useState('receiver') // receiver -> amount -> confirm -> done
  const [phone, setPhone] = useState('')
  const [receiver, setReceiver] = useState(null)
  const [amount, setAmount] = useState('')
  const [quote, setQuote] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [blocked, setBlocked] = useState(false) // the amount is not allowed
  const attempt = useRef(null)
  const amountInput = useRef(null)

  const base = `/wallets/${user.wallet_id}/transfer`

  async function run(action) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(messageOf(err))
    } finally {
      setBusy(false)
    }
  }

  function findReceiver(e) {
    e.preventDefault()
    if (!phone.trim()) return setError("Enter the receiver's phone number.")
    run(async () => {
      const found = await api(`/wallets/lookup/?phone=${encodeURIComponent(phone.trim())}`)
      if (found.wallet_id === user.wallet_id) {
        setError('You cannot transfer to your own wallet.')
        return
      }
      setReceiver(found)
      setStep('amount')
    })
  }

  function getQuote(e) {
    e.preventDefault()
    const value = amount.trim()
    if (!/^\d+(\.\d{1,2})?$/.test(value) || Number(value) <= 0) {
      return setError('Enter an amount above 0 with at most two decimals.')
    }
    run(async () => {
      const data = await api(`${base}/quote/`, {
        method: 'POST',
        body: { to_wallet_id: receiver.wallet_id, amount: value },
      })
      if (!data.can_transfer) {
        setError(data.problem.message)
        setBlocked(true)
        return
      }
      setQuote(data)
      setStep('confirm')
    })
  }

  function send() {
    const body = { to_wallet_id: receiver.wallet_id, amount: quote.amount }
    // Same receiver and amount = same key, so money can't be sent twice.
    const signature = `${body.to_wallet_id}:${body.amount}`
    if (attempt.current?.signature !== signature) {
      attempt.current = { signature, key: crypto.randomUUID() }
    }
    run(async () => {
      const data = await api(`${base}/`, {
        method: 'POST',
        headers: { 'Idempotency-Key': attempt.current.key },
        body,
      })
      setResult(data)
      setStep('done')
    })
  }

  function changeAmount() {
    setAmount('')
    setError('')
    setBlocked(false)
    amountInput.current.focus()
  }

  function goTo(nextStep) {
    setError('')
    setBlocked(false)
    setStep(nextStep)
  }

  function startAgain() {
    attempt.current = null
    setPhone('')
    setAmount('')
    setReceiver(null)
    setQuote(null)
    setResult(null)
    goTo('receiver')
  }

  return (
    <div className="money-page">
      <main className="page">
        <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>

        <section className="card">
          {step === 'receiver' && (
            <form onSubmit={findReceiver} noValidate>
              <h1 className="card-title">Transfer money</h1>
              <p className="card-subtitle">Who do you want to send money to?</p>
              <div className="field">
                <label htmlFor="phone">Receiver's phone number</label>
                <div className="amount-input-wrap">
                  <input id="phone" type="tel" placeholder="01012345678" style={{ paddingLeft: 14 }}
                    value={phone} onChange={(e) => { setPhone(e.target.value); setError('') }} />
                </div>
              </div>
              {error && <p role="alert" style={errorStyle}>{error}</p>}
              <div className="actions">
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  {busy ? 'Searching…' : 'Find Receiver'}
                </button>
              </div>
            </form>
          )}

          {step === 'amount' && (
            <form onSubmit={getQuote} noValidate>
              <h1 className="card-title">Send to {receiver.display_name}</h1>
              <p className="card-subtitle">{phone}</p>
              <div className="field">
                <label htmlFor="amount">Amount</label>
                <div className="amount-input-wrap">
                  <span className="currency-prefix">EGP</span>
                  <input id="amount" ref={amountInput} inputMode="decimal" autoComplete="off" placeholder="250.00"
                    value={amount} onChange={(e) => { setAmount(e.target.value); setError(''); setBlocked(false) }} />
                </div>
                <div className="field-hint">A transfer fee may be added.</div>
              </div>
              {error && <p role="alert" style={errorStyle}>{error}</p>}
              <div className="actions">
                {blocked ? (
                  <button key="change" type="button" className="btn btn-primary" onClick={changeAmount}>
                    Change Amount
                  </button>
                ) : (
                  <>
                    <button type="button" className="btn btn-secondary" disabled={busy}
                      onClick={() => goTo('receiver')}>Change Receiver</button>
                    <button key="continue" type="submit" className="btn btn-primary" disabled={busy}>
                      {busy ? 'Checking…' : 'Continue'}
                    </button>
                  </>
                )}
              </div>
            </form>
          )}

          {step === 'confirm' && (
            <>
              <h1 className="card-title">Confirm transfer</h1>
              <dl className="confirm-summary">
                <div className="confirm-row"><dt>To</dt><dd>{receiver.display_name}</dd></div>
                <div className="confirm-row"><dt>Amount</dt><dd>{formatMoney(quote.amount)} EGP</dd></div>
                <div className="confirm-row"><dt>Fee</dt><dd>{formatMoney(quote.fee)} EGP</dd></div>
                <div className="confirm-row"><dt>Total you pay</dt><dd>{formatMoney(quote.total)} EGP</dd></div>
              </dl>
              {error && <p role="alert" style={errorStyle}>{error}</p>}
              <div className="confirm-actions">
                <button type="button" className="btn btn-secondary" disabled={busy}
                  onClick={() => goTo('amount')}>Edit Amount</button>
                <button type="button" className="btn btn-primary" disabled={busy} onClick={send}>
                  {busy ? 'Sending…' : 'Confirm & Send'}
                </button>
              </div>
            </>
          )}

          {step === 'done' && (
            <div role="status">
              <h1 className="success-title">Transfer successful</h1>
              <dl className="receipt">
                <div className="receipt-row"><dt>To</dt><dd>{receiver.display_name}</dd></div>
                <div className="receipt-row"><dt>Amount</dt><dd>{formatMoney(result.transaction.amount)} EGP</dd></div>
                <div className="receipt-row"><dt>Fee</dt><dd>{formatMoney(result.fee ?? quote.fee)} EGP</dd></div>
                <div className="receipt-row"><dt>Transaction ID</dt><dd>{result.transaction.id}</dd></div>
                <div className="receipt-row"><dt>Date</dt><dd>{formatDate(result.transaction.created_at)}</dd></div>
              </dl>
              <div className="success-actions">
                <button type="button" className="btn btn-secondary" onClick={startAgain}>New Transfer</button>
                <Link to="/dashboard" className="btn btn-primary">Back to Dashboard</Link>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  )
}