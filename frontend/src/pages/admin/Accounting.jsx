import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { formatDate, formatMoney } from '../../utils'
import './Records.css'

const messageOf = (err) => (err.status ? err.message : 'Cannot reach the server.')
const egp = (minor) => `${formatMoney(minor / 100)} EGP`

export default function Accounting() {
  const [balance, setBalance] = useState(null)
  const [runs, setRuns] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    Promise.all([api('/accounting/trial-balance/'), api('/accounting/reconciliations/?page_size=10')])
      .then(([trial, history]) => {
        setBalance(trial)
        setRuns(history.results)
        setError('')
      })
      .catch((err) => setError(messageOf(err)))
  }, [])

  useEffect(load, [load])

  async function reconcile() {
    setBusy(true)
    try {
      await api('/accounting/reconciliations/', { method: 'POST' })
      load()
    } catch (err) {
      setError(messageOf(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="records-page">
      <main className="page">
        <Link to="/admin">← Back to overview</Link>
        <section className="page-header">
          <h1 className="page-title">Accounting and reconciliation</h1>
          <button type="button" className="btn btn-secondary-emerald" onClick={reconcile} disabled={busy}>
            {busy ? 'Running…' : 'Run Reconciliation'}
          </button>
        </section>
        {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}
        {!balance && !error && <p>Loading…</p>}

        {balance && (
          <section className="panel">
            <div className="panel-head">
              <h2 className="panel-title">Trial balance</h2>
              <strong>
                {balance.total_debits === balance.total_credits ? 'Balanced ✓' : 'Not balanced ✗'}
              </strong>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Account</th>
                    <th className="align-right">Debit</th>
                    <th className="align-right">Credit</th>
                  </tr>
                </thead>
                <tbody>
                  {balance.accounts.map((a) => (
                    <tr key={a.account_code}>
                      <td>{a.account_code.replaceAll('_', ' ')}</td>
                      <td className="align-right">{egp(a.debit_minor)}</td>
                      <td className="align-right">{egp(a.credit_minor)}</td>
                    </tr>
                  ))}
                  <tr>
                    <td><strong>Total</strong></td>
                    <td className="align-right"><strong>{egp(balance.total_debits)}</strong></td>
                    <td className="align-right"><strong>{egp(balance.total_credits)}</strong></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        )}

        {runs && (
          <section className="panel" style={{ marginTop: 16 }}>
            <div className="panel-head"><h2 className="panel-title">Recent reconciliation runs</h2></div>
            {runs.length === 0 ? <p style={{ padding: 16 }}>No runs yet.</p> : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>ID</th><th>Status</th><th>Discrepancies</th><th>Run at</th></tr></thead>
                  <tbody>
                    {runs.map((run) => (
                      <tr key={run.id}>
                        <td>{run.id}</td>
                        <td>{run.status}</td>
                        <td>
                          {run.discrepancies?.length ? (
                            <details>
                              <summary>{run.discrepancies.length} found</summary>
                              <pre>{JSON.stringify(run.discrepancies, null, 2)}</pre>
                            </details>
                          ) : 'None'}
                        </td>
                        <td>{formatDate(run.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  )
}
