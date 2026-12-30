import { useCustomerNames } from '../../hooks/useCustomerNames'
import Pagination from '../../components/Pagination'
import { usePaginated } from '../../hooks/usePaginated'
import { Link } from 'react-router-dom'
import { formatDate, cleanText } from '../../utils'
import './Records.css'

const show = (value) =>
  value === null || value === '' ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)

export default function AuditLogs() {
  const names = useCustomerNames().byUser
  const { data, error, page, setPage } = usePaginated('/audit-logs/')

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
                    <th>Date (Cairo)</th><th>Done by</th><th>Action</th><th>Target</th>
                    <th>Old value</th><th>New value</th><th>Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((log) => (
                    <tr key={log.id}>
                      <td>{formatDate(log.created_at)}</td>
                      <td>{names[log.actor_id] ?? (log.actor_id ? 'Administrator' : 'System')}</td>
                      <td>{log.action.replaceAll('_', ' ')}</td>
                      <td>{names[log.entity_id] && log.entity_type === 'user'
                        ? names[log.entity_id] : log.entity_type.replaceAll('_', ' ')}</td>
                      <td>{show(log.old_value)}</td>
                      <td>{show(log.new_value)}</td>
                      <td>{cleanText(show(log.reason))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {data && <Pagination admin data={data} page={page} onChange={setPage} />}
        </section>
      </main>
    </div>
  )
}
