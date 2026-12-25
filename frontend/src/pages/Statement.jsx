import { Link } from 'react-router-dom'
import { useState } from 'react'
import { api } from '../api/client'
import { checkPassword } from '../api/checkPassword'
import { useAuth } from '../context/AuthContext'
import { formatDate, formatMoney } from '../utils'
import './Reports.css'

const TOTALS = [
  ['deposits_minor', 'Deposits'],
  ['withdrawals_minor', 'Withdrawals'],
  ['incoming_transfers_minor', 'Transfers in'],
  ['outgoing_transfers_minor', 'Transfers out'],
  ['fees_paid_minor', 'Fees paid'],
]

const messageOf = (err) => {
  if (err.code === 'INVALID_CREDENTIALS') return 'Incorrect password.'
  return err.status ? err.message : 'Cannot reach the server.'
}

export default function Statement() {
  const { user } = useAuth()
  const [password, setPassword] = useState('')
  const [unlocked, setUnlocked] = useState(false)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [statement, setStatement] = useState(null)
  const [query, setQuery] = useState('') // dates of the statement on screen
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const base = `/wallets/${user.wallet_id}/statement`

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

  async function load() {
    const params = new URLSearchParams()
    if (start) params.set('start_date', start)
    if (end) params.set('end_date', end)
    const nextQuery = params.size ? `?${params}` : ''
    setStatement(await api(`${base}/${nextQuery}`))
    setQuery(nextQuery)
  }

  function unlock(e) {
    e.preventDefault()
    if (!password) return setError('Enter your password.')
    run(async () => {
      await checkPassword(user.email, password)
      setPassword('')
      setUnlocked(true)
      await load()
    })
  }

  function filter(e) {
    e.preventDefault()
    if (start && end && start > end) return setError('The start date is after the end date.')
    run(load)
  }

  function download() {
    run(async () => {
      const blob = await api(`${base}/csv/${query}`, { file: true })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `statement_wallet_${user.wallet_id}.csv`
      link.click()
      URL.revokeObjectURL(link.href)
    })
  }

  return (
    <main className="dashboard">
      <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>
      <h1 className="welcome-title">Account statement</h1>
      {error && <p className="report-error" role="alert">{error}</p>}

      {!unlocked ? (
        <section className="panel">
          <p>A statement shows your balance. Enter your password to view it.</p>
          <form className="report-bar" onSubmit={unlock}>
            <input type="password" autoFocus autoComplete="current-password"
              aria-label="Your password" placeholder="Your password"
              value={password} onChange={(e) => setPassword(e.target.value)} />
            <button type="submit" className="btn-outline" disabled={busy}>
              {busy ? 'Checking…' : 'View Statement'}
            </button>
          </form>
        </section>
      ) : (
        <>
          <form className="panel report-bar" onSubmit={filter}>
            <label>From <input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
            <label>To <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
            <button type="submit" className="btn-outline" disabled={busy}>Apply</button>
            <button type="button" className="btn-outline" disabled={busy || !statement}
              onClick={download}>Download CSV</button>
          </form>

          {statement && (
            <>
              <section className="panel report-summary">
                <div><span>Opening balance</span><strong>{formatMoney(statement.opening_balance)} EGP</strong></div>
                {TOTALS.map(([key, label]) => (
                  <div key={key}>
                    <span>{label}</span>
                    <strong>{formatMoney(statement.totals[key] / 100)} EGP</strong>
                  </div>
                ))}
                <div><span>Closing balance</span><strong>{formatMoney(statement.closing_balance)} EGP</strong></div>
              </section>

              <section className="panel transactions-panel">
                {statement.entries.length === 0 ? <p>No transactions in this period.</p> : (
                  <div className="transactions-table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Description</th>
                          <th className="align-right">Amount</th>
                          <th className="align-right">Balance after</th>
                        </tr>
                      </thead>
                      <tbody>
                        {statement.entries.map((entry) => (
                          <tr key={entry.id}>
                            <td className="tx-date">{formatDate(entry.created_at)}</td>
                            <td>{entry.description || entry.transaction_type}</td>
                            <td className="align-right">
                              <span className={`amount ${entry.amount_minor > 0 ? 'in' : 'out'}`}>
                                {formatMoney(entry.amount)}
                              </span>
                            </td>
                            <td className="align-right">{formatMoney(entry.balance_after)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          )}
        </>
      )}
    </main>
  )
}
