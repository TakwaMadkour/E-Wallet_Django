import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import PasswordInput from '../components/PasswordInput'
import { useAuth } from '../context/AuthContext'
import { initials } from '../utils'
import './Profile.css'

const capitalize = (word) => word[0].toUpperCase() + word.slice(1)

function InfoItem({ label, value, wide, mono }) {
  return (
    <div className={`info-item ${wide ? 'span-2' : ''}`}>
      <div className="info-label">{label}</div>
      <div className={`info-value ${mono ? 'mono' : ''}`}>{value}</div>
    </div>
  )
}

function Field({ label, name, error, hint, wide, children }) {
  return (
    <div className={`field ${wide ? 'span-2' : ''} ${error ? 'has-error' : ''}`}>
      <label htmlFor={name}>{label}</label>
      {children}
      {hint && <div className="field-hint">{hint}</div>}
      {error && <div className="field-error">{error}</div>}
    </div>
  )
}

function EditForm({ onClose, onSaved }) {
  const { user, setUser } = useAuth()
  const [form, setForm] = useState({
    name: user.name, email: user.email, phone: user.phone, current_password: '',
  })
  const [errors, setErrors] = useState({})
  const [alert, setAlert] = useState('')
  const [busy, setBusy] = useState(false)

  function change(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
    setErrors({ ...errors, [e.target.name]: '' })
  }

  async function submit(e) {
    e.preventDefault()
    setAlert('')
    const found = {}
    if (!form.name.trim()) found.name = 'Enter your full name.'
    if (!form.email.trim()) found.email = 'Enter your email address.'
    if (!form.phone.trim()) found.phone = 'Enter your phone number.'
    if (!form.current_password) found.current_password = 'Enter your current password.'
    setErrors(found)
    if (Object.keys(found).length) return

    setBusy(true)
    try {
      setUser(await api('/users/me/', { method: 'PUT', body: form }))
      onSaved()
    } catch (err) {
      if (err.code === 'INVALID_CREDENTIALS') setErrors({ current_password: err.message })
      else if (err.code === 'VALIDATION_ERROR') setAlert(Object.values(err.data).flat().join(' '))
      else setAlert(err.status ? err.message : 'Cannot reach the server.')
      setBusy(false)
    }
  }

  const input = (name, extra) => (
    <div className="input-wrap">
      <input id={name} name={name} value={form[name]} onChange={change} {...extra} />
    </div>
  )

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2 className="card-title">Edit profile</h2>
          <p className="card-subtitle">
            Update your personal details. Your current password is required to save changes.
          </p>
        </div>
      </div>

      {alert && <div className="alert alert-error is-visible" role="alert">{alert}</div>}

      <form onSubmit={submit} noValidate>
        <div className="form-grid">
          <Field label="Full name" name="name" error={errors.name} wide>
            {input('name', { autoComplete: 'name' })}
          </Field>
          <Field label="Email address" name="email" error={errors.email}>
            {input('email', { type: 'email', autoComplete: 'email' })}
          </Field>
          <Field label="Phone number" name="phone" error={errors.phone}
            hint="Egyptian mobile format, e.g. 01012345678 or +201012345678.">
            {input('phone', { type: 'tel', autoComplete: 'tel' })}
          </Field>
        </div>

        <div className="password-confirm-box">
          <p className="password-confirm-title">🔒 Confirm with your current password</p>
          <p className="password-confirm-desc">Required before saving any profile changes.</p>
          <Field label="Current password" name="current_password" error={errors.current_password}>
            <PasswordInput id="current_password" name="current_password"
              autoComplete="current-password" value={form.current_password} onChange={change} />
          </Field>
        </div>

        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Saving…' : 'Save Changes'}
          </button>
          <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </section>
  )
}

export default function Profile() {
  const { user } = useAuth()
  const [editing, setEditing] = useState(false)
  const [saved, setSaved] = useState(false)
  const small = { height: 40, padding: '0 14px', fontSize: '0.84rem' }

  return (
    <div className="profile-page">
      <main className="page">
        <Link to="/dashboard" className="panel-link">← Back to dashboard</Link>

        <section className="page-header">
          <div>
            <h1 className="page-title">Customer profile</h1>
            <p className="page-subtitle">Review and update your personal account information.</p>
          </div>
        </section>

        {saved && (
          <div className="alert alert-success is-visible" role="status">
            Profile updated successfully.
          </div>
        )}

        <section className="card">
          <div className="profile-summary">
            <div className="profile-left">
              <div className="avatar-lg" aria-hidden="true">{initials(user.name)}</div>
              <div>
                <div className="profile-name-row">
                  <h2 className="profile-name" style={{ margin: 0 }}>{user.name}</h2>
                  <span className={`status-pill ${user.status === 'active' ? '' : 'is-inactive'}`}>
                    {capitalize(user.status)}
                  </span>
                </div>
                <div className="profile-meta">{user.email} • {user.phone}</div>
              </div>
            </div>
            <div className="profile-actions">
              <button type="button" className="btn btn-primary" style={small}
                onClick={() => { setEditing(true); setSaved(false) }}>
                Edit Profile
              </button>
              <Link to="/profile/password" className="btn btn-secondary" style={small}>
                Change Password
              </Link>
            </div>
          </div>

          <div className="section-divider">Account information</div>
          <div className="info-grid">
            <InfoItem label="User ID" value={user.id} mono />
            <InfoItem label="Role" value={capitalize(user.role)} />
            <InfoItem label="Full name" value={user.name} />
            <InfoItem label="Account status" value={capitalize(user.status)} />
            <InfoItem label="Email address" value={user.email} />
            <InfoItem label="Phone number" value={user.phone} />
          </div>

          <div className="section-divider">Wallet information</div>
          <div className="info-grid">
            <InfoItem label="Wallet ID" value={user.wallet_id} wide mono />
          </div>
        </section>

        {editing && (
          <EditForm onClose={() => setEditing(false)}
            onSaved={() => { setEditing(false); setSaved(true) }} />
        )}
      </main>
    </div>
  )
}
