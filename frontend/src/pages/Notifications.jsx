import Pagination from '../components/Pagination'
import { usePaginated } from '../hooks/usePaginated'
import { useEffect, useState } from 'react'
import { Link, useOutletContext } from 'react-router-dom'
import { api } from '../api/client'
import { formatDate, errorMessage, cleanText } from '../utils'
import './Reports.css'

const PAGE_SIZE = 10
export default function Notifications() {
  const { setUnread } = useOutletContext()
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [actionError, setError] = useState('')
  const { data, error: loadError, page, setPage, reload } =
    usePaginated(`/notifications/?unread=${unreadOnly}`, PAGE_SIZE)
  const error = loadError || actionError

  // Keep the number on the bell up to date.
  useEffect(() => {
    if (data) setUnread(data.unread_count)
  }, [data, setUnread])

  async function markRead(id) {
    try {
      await api(`/notifications/${id}/read/`, { method: 'POST' })
      // The last item of a filtered page disappears, so go back a page.
      if (unreadOnly && data.results.length === 1 && page > 1) setPage(page - 1)
      else reload()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <main className="dashboard">
      <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>
      <h1 className="welcome-title">Notifications</h1>
      {error && <p className="report-error" role="alert">{error}</p>}
      {!data && !error && <p>Loading…</p>}

      {data && (
        <section className="panel">
          <label>
            <input type="checkbox" checked={unreadOnly}
              onChange={(e) => { setUnreadOnly(e.target.checked) }} />
            {' '}Show unread only
          </label>

          {data.results.length === 0 && <p>No notifications.</p>}
          {data.results.map((item) => (
            <article key={item.id} className={`note ${item.is_read ? '' : 'unread'}`}>
              <div>
                <strong>{item.title}</strong>
                <p>{cleanText(item.message)}</p>
                <small>{formatDate(item.created_at)}</small>
              </div>
              {!item.is_read && (
                <button type="button" className="btn-outline" onClick={() => markRead(item.id)}>
                  Mark as read
                </button>
              )}
            </article>
          ))}

          <Pagination data={data} page={page} onChange={setPage} />
        </section>
      )}
    </main>
  )
}
