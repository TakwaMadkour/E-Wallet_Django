import { useCustomerNames } from '../../hooks/useCustomerNames'
import Pagination from '../../components/Pagination'
import { usePaginated } from '../../hooks/usePaginated'
import { Link } from 'react-router-dom'
import { formatDate, formatMoney, describe } from '../../utils'
import './Records.css'

export default function Ledger() {
  const names = useCustomerNames().byWallet
  const { data, error, page, setPage } = usePaginated('/ledger-entries/')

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
                    <th>Wallet owner</th>
                    <th>Type</th>
                    <th>Description</th>
                    <th className="align-right">Signed amount</th>
                    <th>Created (Cairo)</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((entry) => (
                    <tr key={entry.id}>
                      <td>{names[entry.wallet_id] ?? '—'}</td>
                      <td><span className={`type-pill ${entry.transaction_type}`}>{entry.transaction_type}</span></td>
                      <td>{describe(entry, names)}</td>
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

          {data && <Pagination admin data={data} page={page} onChange={setPage} />}
        </section>
      </main>
    </div>
  )
}
