// Previous / Next buttons. "admin" switches to the admin styling.
export default function Pagination({ data, page, onChange, admin = false }) {
  const button = admin ? 'btn-page' : 'btn-outline'

  return (
    <div className={admin ? 'pagination' : 'report-bar'}>
      <span className={admin ? 'pagination-info' : undefined}>
        Page {page} • {data.count} total
      </span>
      <div className={admin ? 'pagination-buttons' : 'note-actions'}>
        <button type="button" className={button} disabled={!data.previous}
          onClick={() => onChange(page - 1)}>Previous</button>
        <button type="button" className={button} disabled={!data.next}
          onClick={() => onChange(page + 1)}>Next</button>
      </div>
    </div>
  )
}
