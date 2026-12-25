import { useEffect, useState } from 'react'
import { Link, useOutletContext } from 'react-router-dom'
import { api } from '../api/client'
import { formatDate } from '../utils'
import './Reports.css'

const PAGE_SIZE = 10
const messageOf = (err) => (err.status ? err.message : 'Cannot reach the server.')

export default function Notifications() {
  const { setUnread } = useOutletContext()
  const [page, setPage] = useState(1)
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0) // change it to reload the list

  useEffect(() => {
    let cancelled = false
    api(`/notifications/?page=${page}&page_size=${PAGE_SIZE}&unread=${unreadOnly}`)
      .then((result) => {
        if (cancelled) return
        setData(result)
        setUnread(result.unread_count)
        setError('')
      })
      .catch((err) => !cancelled && setError(messageOf(err)))
    return () => { cancelled = true }
  }, [page, unreadOnly, version, setUnread])

  async function markRead(id) {
    try {
      await api(`/notifications/${id}/read/`, { method: 'POST' })
      // The last item of a filtered page disappears, so go back a page.
      if (unreadOnly && data.results.length === 1 && page > 1) setPage(page - 1)
      else setVersion(version + 1)
    } catch (err) {
      setError(messageOf(err))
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
              onChange={(e) => { setUnreadOnly(e.target.checked); setPage(1) }} />
            {' '}Show unread only
          </label>

          {data.results.length === 0 && <p>No notifications.</p>}
          {data.results.map((item) => (
            <article key={item.id} className={`note ${item.is_read ? '' : 'unread'}`}>
              <div>
                <strong>{item.title}</strong>
                <p>{item.message}</p>
                <small>{formatDate(item.created_at)}</small>
              </div>
              {!item.is_read && (
                <button type="button" className="btn-outline" onClick={() => markRead(item.id)}>
                  Mark as read
                </button>
              )}
            </article>
          ))}

          <div className="report-bar">
            <button type="button" className="btn-outline" disabled={!data.previous}
              onClick={() => setPage(page - 1)}>Previous</button>
            <span>Page {page}</span>
            <button type="button" className="btn-outline" disabled={!data.next}
              onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </section>
      )}
    </main>
  )
}
