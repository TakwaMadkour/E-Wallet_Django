import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { formatMoney } from '../../utils'
import CustomPolicies from './CustomPolicies'
import './Records.css'
import './Customers.css' // for the edit window

const messageOf = (err) => (err.status ? err.message : 'Cannot reach the server.')

// Django stores piastres and basis points; admins see EGP and percent (both are value / 100).
const isPercent = (key) => key === 'transfer_fee_bps'
const unit = (key) => (isPercent(key) ? '%' : 'EGP')
const label = (policy) => policy.label.replace(/ \(.*\)$/, '')

function EditModal({ policy, onClose, onSaved }) {
  const [value, setValue] = useState(String(policy.value / 100))
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function save() {
    if (!/^\d+(\.\d{1,2})?$/.test(value.trim())) {
      return setError('Enter 0 or more, with at most two decimals.')
    }
    if (!reason.trim()) return setError('Please provide a reason for this change.')
    setBusy(true)
    try {
      await api(`/policies/${policy.key}/`, {
        method: 'PUT',
        body: { value: Math.round(Number(value) * 100), reason: reason.trim() },
      })
      onSaved(`${label(policy)} was updated.`)
    } catch (err) {
      setError(messageOf(err))
      setBusy(false)
    }
  }

  return (
    <div className="customers-page">
      <div className="modal-backdrop is-visible" role="dialog" aria-modal="true">
        <div className="modal">
          <div className="modal-head">
            <div>
              <h2 className="modal-title">{label(policy)}</h2>
              <p className="modal-desc">The change applies to new transactions and is audited.</p>
            </div>
          </div>
          <div className="modal-body">
            <div className={`modal-field ${error ? 'has-error' : ''}`}>
              <label htmlFor="value"><span>New value ({unit(policy.key)})</span></label>
              <input id="value" inputMode="decimal" value={value} autoFocus
                style={{ width: '100%', height: 42, padding: '0 12px', marginBottom: 12 }}
                onChange={(e) => { setValue(e.target.value); setError('') }} />
              <label htmlFor="reason">
                <span>Reason</span>
                <span className="char-count">{reason.length} / 500</span>
              </label>
              <textarea id="reason" maxLength={500} value={reason}
                onChange={(e) => { setReason(e.target.value); setError('') }} />
              <div className="modal-error">{error}</div>
            </div>
          </div>
          <div className="modal-foot">
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={onClose}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={save}>
              {busy ? 'Saving…' : 'Save'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function Policies() {
  const [policies, setPolicies] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [selected, setSelected] = useState(null)

  const load = useCallback(() => {
    api('/policies/')
      .then(setPolicies)
      .catch((err) => setError(messageOf(err)))
  }, [])

  useEffect(load, [load])

  return (
    <div className="records-page">
      <main className="page">
        <Link to="/admin">← Back to overview</Link>
        <section className="page-header">
          <h1 className="page-title">Financial policies</h1>
        </section>
        {error && <p role="alert" style={{ color: '#c62828' }}>{error}</p>}
        {success && <p role="status">{success}</p>}

        <section className="panel">
          <div className="panel-head"><h2 className="panel-title">Limits and fees</h2></div>
          {!policies && !error && <p style={{ padding: 16 }}>Loading…</p>}
          {policies && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Policy</th>
                    <th className="align-right">Current value</th>
                    <th className="align-right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {policies.map((p) => (
                    <tr key={p.key}>
                      <td>{label(p)}</td>
                      <td className="align-right">{formatMoney(p.value / 100)} {unit(p.key)}</td>
                      <td className="align-right">
                        <button type="button" className="action-btn"
                          onClick={() => { setSelected(p); setSuccess('') }}>Edit</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <CustomPolicies />
      </main>

      {selected && (
        <EditModal policy={selected} onClose={() => setSelected(null)}
          onSaved={(message) => { setSelected(null); setSuccess(message); load() }} />
      )}
    </div>
  )
}
