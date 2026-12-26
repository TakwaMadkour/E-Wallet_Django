import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { formatDate, formatMoney } from '../../utils'
import './Records.css'

export default function Ledger() {
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api(`/ledger-entries/?page=${page}`)
      .then((result) => {
        if (cancelled) return
        setData(result)
        setError('')
      })
      .catch((err) => !cancelled && setError(err.status ? err.message : 'Cannot reach the server.'))
    return () => { cancelled = true }
  }, [page])

  return (
    <div className="records-page">
      <main className="page">
        <Link to="/admin">← Back to overview</Link>
        <section className="page-header">
          <h1 className="page-title">Ledger entries</h1>
        </section>

        {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}

        <section className="panel">
          <div className="panel-head">
            <h2 className="panel-title">Wallet ledger entries</h2>
          </div>
          {!data && !error && <p style={{ padding: 16 }}>Loading…</p>}
          {data?.results.length === 0 && <p style={{ padding: 16 }}>No ledger entries yet.</p>}

          {data?.results.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Entry ID</th>
                    <th>Wallet ID</th>
                    <th>Transaction ID</th>
                    <th>Type</th>
                    <th>Description</th>
                    <th className="align-right">Signed amount</th>
                    <th>Created (Cairo)</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((entry) => (
                    <tr key={entry.id}>
                      <td>{entry.id}</td>
                      <td>{entry.wallet_id}</td>
                      <td>{entry.transaction_id}</td>
                      <td><span className={`type-pill ${entry.transaction_type}`}>{entry.transaction_type}</span></td>
                      <td>{entry.description || '—'}</td>
                      <td className="align-right"
                        style={{ color: entry.amount_minor > 0 ? '#12805c' : '#c62828' }}>
                        {entry.amount_minor > 0 ? '+' : ''}{formatMoney(entry.amount)} EGP
                      </td>
                      <td>{formatDate(entry.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {data && (
            <div className="pagination">
              <div className="pagination-info">Page {page} • {data.count} total</div>
              <div className="pagination-buttons">
                <button type="button" className="btn-page" disabled={!data.previous}
                  onClick={() => setPage(page - 1)}>Previous Page</button>
                <button type="button" className="btn-page" disabled={!data.next}
                  onClick={() => setPage(page + 1)}>Next Page</button>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  )
}
