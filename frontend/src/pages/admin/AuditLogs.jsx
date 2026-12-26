import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { formatDate } from '../../utils'
import './Records.css'

const show = (value) =>
  value === null || value === '' ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)

export default function AuditLogs() {
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api(`/audit-logs/?page=${page}`)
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
          <h1 className="page-title">Audit logs</h1>
        </section>
        {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}

        <section className="panel">
          <div className="panel-head"><h2 className="panel-title">Audit trail</h2></div>
          {!data && !error && <p style={{ padding: 16 }}>Loading…</p>}
          {data?.results.length === 0 && <p style={{ padding: 16 }}>Nothing recorded yet.</p>}
          {data?.results.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Date (Cairo)</th><th>Actor ID</th><th>Action</th><th>Target</th>
                    <th>Old value</th><th>New value</th><th>Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((log) => (
                    <tr key={log.id}>
                      <td>{formatDate(log.created_at)}</td>
                      <td>{show(log.actor_id)}</td>
                      <td>{log.action.replaceAll('_', ' ')}</td>
                      <td>{log.entity_type} #{log.entity_id}</td>
                      <td>{show(log.old_value)}</td>
                      <td>{show(log.new_value)}</td>
                      <td>{show(log.reason)}</td>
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
