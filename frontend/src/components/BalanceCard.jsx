import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { checkPassword } from '../api/checkPassword'
import { formatMoney } from '../utils'
import './BalanceCard.css'

const HIDE_AFTER_MS = 30_000

// The balance stays hidden until the customer enters their password.
export default function BalanceCard() {
  const { user } = useAuth()
  const [wallet, setWallet] = useState(null) // null = hidden
  const [asking, setAsking] = useState(false)
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [checking, setChecking] = useState(false)

  // Hide the balance again after a while.
  useEffect(() => {
    if (!wallet) return
    const timer = setTimeout(() => setWallet(null), HIDE_AFTER_MS)
    return () => clearTimeout(timer)
  }, [wallet])

  function close() {
    setAsking(false)
    setPassword('')
    setError('')
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!password) return setError('Enter your password.')
    setChecking(true)
    setError('')
    try {
      await checkPassword(user.email, password)
      setWallet(await api('/wallets/me/'))
      close()
    } catch (err) {
      if (err.code === 'INVALID_CREDENTIALS') setError('Incorrect password.')
      else setError(err.status ? err.message : 'Cannot reach the server.')
    } finally {
      setChecking(false)
    }
  }

  return (
    <article className="balance-card">
      <div className="balance-top">
        <div>
          <div className="balance-label">Wallet balance</div>
          <div className="balance-amount">
            <span className="balance-value">{wallet ? formatMoney(wallet.balance) : '••••••'}</span>
            <span className="balance-currency">EGP</span>
          </div>
        </div>
        <span className="wallet-status">{user.status}</span>
      </div>

      {asking ? (
        <form className="reveal-form" onSubmit={handleSubmit}>
          <input type="password" autoFocus autoComplete="current-password"
            aria-label="Your password" placeholder="Your password"
            value={password} onChange={(e) => setPassword(e.target.value)} />
          <button type="submit" disabled={checking}>{checking ? 'Checking…' : 'Confirm'}</button>
          <button type="button" className="cancel" onClick={close}>Cancel</button>
          {error && <p role="alert">{error}</p>}
        </form>
      ) : (
        <div className="reveal-form">
          <button type="button" onClick={() => (wallet ? setWallet(null) : setAsking(true))}>
            {wallet ? 'Hide balance' : 'Show balance'}
          </button>
        </div>
      )}

      <div className="balance-meta">
        <div className="balance-meta-item">
          <span>Wallet ID</span>
          <strong>{user.wallet_id}</strong>
        </div>
      </div>
    </article>
  )
}
