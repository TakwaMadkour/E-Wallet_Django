import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import { formatDate, formatMoney } from '../../utils'
import './Records.css'

const messageOf = (err) => (err.status ? err.message : 'Cannot reach the server.')

function Table({ entries, withBalance }) {
  if (entries.length === 0) return <p style={{ padding: 16 }}>No transactions.</p>
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date (Cairo)</th><th>Type</th><th>Description</th>
            <th className="align-right">Amount</th>
            {withBalance && <th className="align-right">Balance after</th>}
          </tr>
        </thead>
        <tbody>
          {entries.map((e) => (
            <tr key={e.id}>
              <td>{formatDate(e.created_at)}</td>
              <td><span className={`type-pill ${e.transaction_type}`}>{e.transaction_type}</span></td>
              <td>{e.description || '—'}</td>
              <td className="align-right">{formatMoney(e.amount)} EGP</td>
              {withBalance && <td className="align-right">{formatMoney(e.balance_after)} EGP</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function CustomerActivity() {
  const { walletId } = useParams()
  const [tab, setTab] = useState('history')
  const [page, setPage] = useState(1)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [applied, setApplied] = useState('') // date part of the query string
  const [result, setResult] = useState(null) // { tab, data }
  const [error, setError] = useState('')

  const base = `/wallets/${walletId}`

  useEffect(() => {
    let cancelled = false
    const url = tab === 'history'
      ? `${base}/history/?page=${page}&${applied}`
      : `${base}/statement/?${applied}`
    api(url)
      .then((data) => {
        if (cancelled) return
        setResult({ tab, data })
        setError('')
      })
      .catch((err) => !cancelled && setError(messageOf(err)))
    return () => { cancelled = true }
  }, [base, tab, page, applied])

  function apply(e) {
    e.preventDefault()
    if (start && end && start > end) return setError('The start date is after the end date.')
    const params = new URLSearchParams()
    if (start) params.set('start_date', start)
    if (end) params.set('end_date', end)
    setError('')
    setPage(1)
    setApplied(params.toString())
  }

  async function download() {
    try {
      const blob = await api(`${base}/statement/csv/?${applied}`, { file: true })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `statement_wallet_${walletId}.csv`
      link.click()
      URL.revokeObjectURL(link.href)
    } catch (err) {
      setError(messageOf(err))
    }
  }

  const data = result?.tab === tab ? result.data : null

  return (
    <div className="records-page">
      <main className="page">
        <Link to="/admin/customers">← Back to customers</Link>
        <section className="page-header">
          <h1 className="page-title">Wallet {walletId}</h1>
          <div>
            <button type="button" className="action-btn" disabled={tab === 'history'}
              onClick={() => setTab('history')}>History</button>{' '}
            <button type="button" className="action-btn" disabled={tab === 'statement'}
              onClick={() => setTab('statement')}>Statement</button>
          </div>
        </section>

        <form onSubmit={apply} style={{ display: 'flex', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
          <label>From <input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
          <label>To <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
          <button type="submit" className="action-btn">Apply</button>
          {tab === 'statement' && (
            <button type="button" className="action-btn" onClick={download}>Download CSV</button>
          )}
        </form>

        {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}
        {!data && !error && <p>Loading…</p>}

        {data && tab === 'history' && (
          <section className="panel">
            <Table entries={data.results} />
            <div className="pagination">
              <div className="pagination-info">Page {page} • {data.count} total</div>
              <div className="pagination-buttons">
                <button type="button" className="btn-page" disabled={!data.previous}
                  onClick={() => setPage(page - 1)}>Previous Page</button>
                <button type="button" className="btn-page" disabled={!data.next}
                  onClick={() => setPage(page + 1)}>Next Page</button>
              </div>
            </div>
          </section>
        )}

        {data && tab === 'statement' && (
          <section className="panel">
            <div className="panel-head">
              <span>Opening: <strong>{formatMoney(data.opening_balance)} EGP</strong></span>
              <span>Closing: <strong>{formatMoney(data.closing_balance)} EGP</strong></span>
            </div>
            <Table entries={data.entries} withBalance />
          </section>
        )}
      </main>
    </div>
  )
}
