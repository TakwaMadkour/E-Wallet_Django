import { formatDate, formatMoney } from '../utils'

const PILL = { deposit: 'deposit', withdrawal: 'withdraw' }

function TransactionRow({ entry }) {
  const incoming = entry.amount_minor > 0
  const direction = incoming ? 'in' : 'out'

  return (
    <tr>
      <td>
        <div className="tx-desc">
          <span className={`tx-icon ${direction}`}>{incoming ? '↓' : '↑'}</span>
          <div>
            <div className="tx-title">{entry.description || entry.transaction_type}</div>
            <div className="tx-sub">{incoming ? 'Money received' : 'Money sent'}</div>
          </div>
        </div>
      </td>
      <td>
        <span className={`type-pill ${PILL[entry.transaction_type] || 'transfer'}`}>
          {entry.transaction_type}
        </span>
      </td>
      <td className="tx-date">{formatDate(entry.created_at)}</td>
      <td className="align-right">
        <span className={`amount ${direction}`}>
          {incoming ? '+' : '−'} {formatMoney(Math.abs(Number(entry.amount)))} EGP
        </span>
      </td>
    </tr>
  )
}

export default function TransactionTable({ entries }) {
  return (
    <div className="transactions-table-wrap">
      <table>
        <thead>
          <tr>
            <th>Description</th>
            <th>Type</th>
            <th>Date</th>
            <th className="align-right">Amount</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => <TransactionRow key={entry.id} entry={entry} />)}
        </tbody>
      </table>
    </div>
  )
}
