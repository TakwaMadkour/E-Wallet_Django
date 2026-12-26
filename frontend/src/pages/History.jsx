import { Link } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import TransactionTable from '../components/TransactionTable'
import { useAuth } from '../context/AuthContext'
import './Reports.css'

const PAGE_SIZE = 10
const EMPTY = {
  search: '', type: '', direction: '', start_date: '', end_date: '', min_amount: '', max_amount: '',
}

const messageOf = (err) => {
  if (err.code === 'VALIDATION_ERROR') return Object.values(err.data).flat().join(' ')
  return err.status ? err.message : 'Cannot reach the server.'
}

export default function History() {
  const { user } = useAuth()
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState(EMPTY) // what is typed
  const [filters, setFilters] = useState(EMPTY) // what is applied

  useEffect(() => {
    let cancelled = false
    const params = new URLSearchParams({ page, page_size: PAGE_SIZE })
    for (const [name, value] of Object.entries(filters)) {
      if (value) params.set(name, value)
    }
    api(`/wallets/${user.wallet_id}/history/?${params}`)
      .then((result) => {
        if (cancelled) return
        setData(result)
        setError('')
      })
      .catch((err) => {
        if (cancelled) return
        setData(null)
        setError(messageOf(err))
      })
    return () => { cancelled = true }
  }, [user.wallet_id, page, filters])

  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  function apply(next) {
    setError('')
    setData(null)
    setPage(1)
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

  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <main className="dashboard">
      <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>
      <h1 className="welcome-title">Transaction history</h1>
      <form className="panel history-filters" onSubmit={submit}>
        {input('search', 'Search', { placeholder: 'Description or transaction ID', maxLength: 100 })}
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
