import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client'
import { formatMoney } from '../../utils'

const messageOf = (err) => {
  if (err.code === 'VALIDATION_ERROR') return Object.values(err.data).flat().join(' ')
  return err.status ? err.message : 'Cannot reach the server.'
}

const OPERATIONS = { deposit: 'Deposit', withdrawal: 'Withdrawal', transfer: 'Transfer' }
const RULES = {
  min_amount: 'Minimum amount',
  max_amount: 'Maximum amount',
  daily_total: 'Daily total limit',
  monthly_total: 'Monthly total limit',
  daily_count: 'Operations per day',
}
const EMPTY = { name: '', operation: 'deposit', rule: 'max_amount', value: '', reason: '' }
const inputStyle = { width: '100%', height: 42, padding: '0 12px', marginBottom: 12 }

// Money is stored in piastres; a count is stored as it is.
const isCount = (rule) => rule === 'daily_count'
const display = (p) => (isCount(p.rule) ? `${p.value} per day` : `${formatMoney(p.value / 100)} EGP`)

function toStored(text, rule) {
  const pattern = isCount(rule) ? /^\d+$/ : /^\d+(\.\d{1,2})?$/
  if (!pattern.test(text.trim()) || Number(text) <= 0) return null
  return isCount(rule) ? Number(text) : Math.round(Number(text) * 100)
}

// Used both to add a rule (no "policy") and to edit one.
function PolicyModal({ policy, onClose, onSaved }) {
  const [form, setForm] = useState(
    policy
      ? { ...policy, value: String(isCount(policy.rule) ? policy.value : policy.value / 100), reason: '' }
      : EMPTY,
  )
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const change = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value })
    setError('')
  }

  async function save(e) {
    e.preventDefault()
    const value = toStored(form.value, form.rule)
    if (!form.name.trim()) return setError('Give the policy a name.')
    if (value === null) {
      return setError(isCount(form.rule)
        ? 'Enter a whole number above 0.'
        : 'Enter an amount above 0 with at most two decimals.')
    }
    if (!form.reason.trim()) return setError('Please provide a reason.')
    setBusy(true)
    try {
      await api(policy ? `/policies/custom/${policy.id}/` : '/policies/custom/', {
        method: policy ? 'PATCH' : 'POST',
        body: policy
          ? { value, reason: form.reason.trim() }
          : { name: form.name.trim(), operation: form.operation, rule: form.rule,
              value, reason: form.reason.trim() },
      })
      onSaved()
    } catch (err) {
      setError(messageOf(err))
      setBusy(false)
    }
  }

  const select = (name, label, options) => (
    <label>
      {label}
      <select name={name} value={form[name]} onChange={change} style={inputStyle}>
        {Object.entries(options).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
    </label>
  )

  return (
    <div className="customers-page">
      <div className="modal-backdrop is-visible" role="dialog" aria-modal="true">
        <form className="modal" onSubmit={save} noValidate>
          <div className="modal-head">
            <h2 className="modal-title">{policy ? `Edit: ${policy.name}` : 'Add policy'}</h2>
          </div>
          <div className="modal-body">
            {!policy && (
              <>
                <label>
                  Name (customers see it when blocked)
                  <input name="name" maxLength={80} autoFocus value={form.name}
                    onChange={change} style={inputStyle} />
                </label>
                {select('operation', 'Applies to', OPERATIONS)}
                {select('rule', 'Type of limit', RULES)}
              </>
            )}
            <label>
              {isCount(form.rule) ? 'Maximum number per day' : 'Amount (EGP)'}
              <input name="value" inputMode="decimal" value={form.value}
                onChange={change} style={inputStyle} />
            </label>
            <div className={`modal-field ${error ? 'has-error' : ''}`}>
              <label htmlFor="reason"><span>Reason</span></label>
              <textarea id="reason" name="reason" maxLength={500} value={form.reason}
                onChange={change} />
              <div className="modal-error">{error}</div>
            </div>
          </div>
          <div className="modal-foot">
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? 'Saving…' : 'Save'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function CustomPolicies() {
  const [policies, setPolicies] = useState(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(null) // 'new', a policy, or null

  const load = useCallback(() => {
    api('/policies/custom/')
      .then((list) => {
        setPolicies(list)
        setError('')
      })
      .catch((err) => setError(messageOf(err)))
  }, [])

  useEffect(load, [load])

  async function toggle(policy) {
    const action = policy.is_active ? 'Switch off' : 'Switch on'
    if (!window.confirm(`${action} "${policy.name}"?`)) return
    try {
      await api(`/policies/custom/${policy.id}/`, {
        method: 'PATCH',
        body: { is_active: !policy.is_active, reason: `${action} by admin` },
      })
      load()
    } catch (err) {
      setError(messageOf(err))
    }
  }

  return (
    <section className="panel" style={{ marginTop: 16 }}>
      <div className="panel-head">
        <h2 className="panel-title">Custom policies</h2>
        <button type="button" className="btn btn-secondary-emerald"
          onClick={() => setEditing('new')}>+ Add Policy</button>
      </div>
      {error && <p role="alert" style={{ color: '#c62828', padding: 16 }}>{error}</p>}
      {policies?.length === 0 && <p style={{ padding: 16 }}>No custom policies yet.</p>}

      {policies?.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Name</th><th>Applies to</th><th>Type</th><th>Value</th><th>Status</th>
                <th className="align-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {policies.map((p) => (
                <tr key={p.id}>
                  <td>{p.name}</td>
                  <td>{OPERATIONS[p.operation]}</td>
                  <td>{RULES[p.rule]}</td>
                  <td>{display(p)}</td>
                  <td>{p.is_active ? 'Active' : 'Off'}</td>
                  <td className="align-right">
                    <button type="button" className="action-btn" onClick={() => setEditing(p)}>
                      Edit
                    </button>{' '}
                    <button type="button" className="action-btn" onClick={() => toggle(p)}>
                      {p.is_active ? 'Switch Off' : 'Switch On'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {editing && (
        <PolicyModal policy={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load() }} />
      )}
    </section>
  )
}
