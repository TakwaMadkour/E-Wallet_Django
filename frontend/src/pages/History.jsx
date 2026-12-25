import { Link } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import TransactionTable from '../components/TransactionTable'
import { useAuth } from '../context/AuthContext'
import './Reports.css'

const PAGE_SIZE = 10

export default function History() {
  const { user } = useAuth()
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api(`/wallets/${user.wallet_id}/history/?page=${page}&page_size=${PAGE_SIZE}`)
      .then((result) => {
        if (cancelled) return
        setData(result)
        setError('')
      })
      .catch((err) => !cancelled && setError(err.status ? err.message : 'Cannot reach the server.'))
    return () => { cancelled = true }
  }, [user.wallet_id, page])

  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <main className="dashboard">
      <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>
      <h1 className="welcome-title">Transaction history</h1>
      {error && <p className="report-error" role="alert">{error}</p>}
      {!data && !error && <p>Loading…</p>}

      {data && (
        <section className="panel transactions-panel">
          {data.results.length === 0
            ? <p>No transactions yet.</p>
            : <TransactionTable entries={data.results} />}
          <div className="report-bar">
            <button type="button" className="btn-outline" disabled={!data.previous}
              onClick={() => setPage(page - 1)}>Previous</button>
            <span>Page {page} of {pages}</span>
            <button type="button" className="btn-outline" disabled={!data.next}
              onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </section>
      )}
    </main>
  )
}
