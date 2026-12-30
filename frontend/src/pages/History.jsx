import Pagination from '../components/Pagination'
import { usePaginated } from '../hooks/usePaginated'
import { Link } from 'react-router-dom'
import { useState } from 'react'
import TransactionTable from '../components/TransactionTable'
import { useAuth } from '../context/AuthContext'
import './Reports.css'

const PAGE_SIZE = 10
const EMPTY = {
  search: '', type: '', direction: '', start_date: '', end_date: '', min_amount: '', max_amount: '',
}

export default function History() {
  const { user } = useAuth()
  const [form, setForm] = useState(EMPTY) // what is typed
  const [filters, setFilters] = useState(EMPTY) // what is applied

  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value))
  const { data, error, page, setPage, reload } =
    usePaginated(`/wallets/${user.wallet_id}/history/?${params}`, PAGE_SIZE)

  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  function apply(next) {
    setPage(1)
    reload()
    setFilters({ ...next, search: next.search.trim() })
  }

  function submit(e) {
    e.preventDefault()
    apply(form)
  }

  function clear() {
    setForm(EMPTY)
    apply(EMPTY)
  }

  const filtering = Object.values(filters).some(Boolean)
  const input = (name, label, props) => (
    <label>
      {label}
      <input name={name} value={form[name]} onChange={change} {...props} />
    </label>
  )
  const select = (name, label, options) => (
    <label>
      {label}
      <select name={name} value={form[name]} onChange={change}>
        <option value="">All</option>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </label>
  )

  return (
    <main className="dashboard">
      <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>
      <h1 className="welcome-title">Transaction history</h1>
      <form className="panel history-filters" onSubmit={submit}>
        {input('search', 'Search', { placeholder: 'e.g. deposit or reversal', maxLength: 100 })}
        {select('type', 'Type', [['deposit', 'Deposit'], ['withdrawal', 'Withdrawal'],
          ['transfer', 'Transfer'], ['reversal', 'Reversal']])}
        {select('direction', 'Direction', [['in', 'Money in'], ['out', 'Money out']])}
        {input('start_date', 'From', { type: 'date' })}
        {input('end_date', 'To', { type: 'date' })}
        {input('min_amount', 'Min amount (EGP)', { type: 'number', min: 0, step: '0.01' })}
        {input('max_amount', 'Max amount (EGP)', { type: 'number', min: 0, step: '0.01' })}
        <div className="history-buttons">
          <button type="submit" className="btn-outline">Apply</button>
          <button type="button" className="btn-outline" onClick={clear}>Clear</button>
        </div>
      </form>

      {error && <p className="report-error" role="alert">{error}</p>}
      {!data && !error && <p>Loading…</p>}

      {data && (
        <section className="panel transactions-panel">
          {data.results.length === 0
            ? <p>{filtering ? 'No transactions match your filters.' : 'No transactions yet.'}</p>
            : <TransactionTable entries={data.results} />}
          <Pagination data={data} page={page} onChange={setPage} />
        </section>
      )}
    </main>
  )
}
