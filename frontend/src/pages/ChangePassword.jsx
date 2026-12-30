import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import PasswordInput from '../components/PasswordInput'
import { useAuth } from '../context/AuthContext'
import './ChangePassword.css'
import { errorMessage } from '../utils'

const FIELDS = [
  ['current_password', 'Current password', 'Enter your current password', 'current-password'],
  ['new_password', 'New password', 'Minimum 12 characters', 'new-password'],
  ['confirm_password', 'Confirm new password', 'Re-enter your new password', 'new-password'],
]

export default function ChangePassword() {
  const { user, logout } = useAuth()
  const isAdmin = user.role === 'admin'
  const back = isAdmin ? '/admin' : '/profile'
  const navigate = useNavigate()
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm_password: '' })
  const [errors, setErrors] = useState({})
  const [alert, setAlert] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)

  const rules = [
    ['At least 12 characters', form.new_password.length >= 12],
    ['Not only numbers', /\D/.test(form.new_password)],
  ]

  function change(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
    setErrors({ ...errors, [e.target.name]: '' })
  }

  async function submit(e) {
    e.preventDefault()
    setAlert('')
    const found = {}
    if (!form.current_password) found.current_password = 'Enter your current password.'
    if (!rules.every(([, met]) => met)) found.new_password = 'The new password does not meet the rules.'
    if (form.new_password !== form.confirm_password) found.confirm_password = 'The passwords do not match.'
    setErrors(found)
    if (Object.keys(found).length) return

    setBusy(true)
    try {
      await api('/users/me/change-password/', {
        method: 'POST',
        body: { current_password: form.current_password, new_password: form.new_password },
      })
      setDone(true)
    } catch (err) {
      if (err.code === 'INVALID_CREDENTIALS') setErrors({ current_password: err.message })
      else if (err.code === 'INVALID_PASSWORD') setErrors({ new_password: err.message })
      else setAlert(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="password-page">
      <main className="page">
        <section className="card">
          {done ? (
            <div className="success-view is-visible" role="status">
              <h2 className="success-title">Password changed</h2>
              <p className="success-text">Your password has been updated securely.</p>
              <div className="session-warning" role="note">
                <span>
                  For your security, <strong>your old sessions no longer work</strong>.
                  Log in again with your new password.
                </span>
              </div>
              <button type="button" className="btn btn-primary" style={{ width: '100%' }}
                onClick={logout}>
                Return to Login
              </button>
            </div>
          ) : (
            <>
              <div className="card-header">
                <h1 className="card-title">Change password</h1>
                <p className="card-subtitle">
                  Update your account password. All existing sessions stop working after a change.
                </p>
              </div>

              {alert && <div className="alert alert-error is-visible" role="alert">{alert}</div>}

              <form onSubmit={submit} noValidate>
                {FIELDS.map(([name, label, placeholder, autoComplete]) => (
                  <div key={name} className={`field ${errors[name] ? 'has-error' : ''}`}>
                    <label htmlFor={name}>{label}</label>
                    <PasswordInput id={name} name={name} placeholder={placeholder}
                      autoComplete={autoComplete} value={form[name]} onChange={change} />
                    {name === 'new_password' && (
                      <ul className="password-rules">
                        {rules.map(([text, met]) => (
                          <li key={text} className={met ? 'is-met' : ''}>
                            <span>{met ? '✓' : '○'} {text}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {errors[name] && <div className="field-error"><span>{errors[name]}</span></div>}
                  </div>
                ))}

                <div className="actions">
                  <button type="button" className="btn btn-secondary" onClick={() => navigate(back)}>
                    Cancel
                  </button>
                  <button type="submit" className="btn btn-primary" disabled={busy}>
                    {busy ? 'Updating…' : 'Update Password'}
                  </button>
                </div>
              </form>
              <Link to={isAdmin ? '/admin' : '/dashboard'} className="panel-link">← Back to dashboard</Link>
            </>
          )}
        </section>
      </main>
    </div>
  )
}
