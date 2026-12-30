import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import './Register.css'
import { errorMessage } from '../utils'

const EMPTY = { name: '', email: '', phone: '', password: '' }

// Django error codes that belong to one particular input.
const CODE_TO_FIELD = {
  INVALID_EMAIL: 'email',
  INVALID_PHONE: 'phone',
  INVALID_PASSWORD: 'password',
}

function Field({ label, name, error, hint, children, ...inputProps }) {
  return (
    <div className={`field ${error ? 'has-error' : ''}`}>
      <label htmlFor={name}>{label}</label>
      <div className="input-wrap">
        <input id={name} name={name} style={{ paddingLeft: 14 }} {...inputProps} />
        {children}
      </div>
      {hint && <div className="field-hint">{hint}</div>}
      {error && <div className="field-error">{error}</div>}
    </div>
  )
}

export default function Register() {
  const { user, login } = useAuth()
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [alert, setAlert] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [created, setCreated] = useState(null)

  if (user) return <Navigate to="/" replace />

  function handleChange(e) {
    const { name, value } = e.target
    setForm({ ...form, [name]: value })
    setErrors({ ...errors, [name]: '' })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setAlert('')

    const found = {}
    if (!form.name.trim()) found.name = 'Enter your full name.'
    if (!form.email.trim()) found.email = 'Enter your email address.'
    if (!form.phone.trim()) found.phone = 'Enter your phone number.'
    if (form.password.length < 12) found.password = 'Use at least 12 characters.'
    setErrors(found)
    if (Object.keys(found).length) return

    setSubmitting(true)
    try {
      setCreated(await api('/auth/register/', { method: 'POST', body: form, auth: false }))
    } catch (err) {
      if (err.code === 'VALIDATION_ERROR') {
        const fromServer = {}
        for (const [field, messages] of Object.entries(err.data)) {
          fromServer[field] = [messages].flat().join(' ')
        }
        setErrors(fromServer)
      } else if (CODE_TO_FIELD[err.code]) {
        setErrors({ [CODE_TO_FIELD[err.code]]: err.message })
      } else {
        setAlert(errorMessage(err))
      }
    } finally {
      setSubmitting(false)
    }
  }

  async function handleContinue() {
    try {
      await login(created.email, form.password, false)
    } catch (err) {
      setAlert(err.message)
    }
  }

  return (
    <div className="auth-page register-page">
      <header className="mobile-brand">
        <span className="brand-name">VaultPay</span>
        <Link to="/login" className="mobile-login-link">Log In</Link>
      </header>

      <main className="auth-container">
        <section className="auth-card">
          <div className="desktop-brand">
            <span className="brand-name">VaultPay</span>
          </div>

          {alert && <div className="alert alert-error is-visible" role="alert">{alert}</div>}

          {created ? (
            <div className="success-view is-visible" role="status">
              <h2 className="success-title">Account created</h2>
              <p className="success-text">Your VaultPay account and EGP e-wallet are ready.</p>
              <dl className="success-details">
                <div><dt>Email</dt><dd>{created.email}</dd></div>
                <div><dt>Phone</dt><dd>{created.phone}</dd></div>
              </dl>
              <button type="button" className="btn btn-primary" onClick={handleContinue}>
                Continue to Customer Dashboard
              </button>
              <div className="secondary-action">
                <Link to="/login" className="link-primary">Go to Log In</Link>
              </div>
            </div>
          ) : (
            <>
              <div className="form-header">
                <h1 className="form-title">Create your account</h1>
                <p className="form-subtitle">Your EGP e-wallet is created automatically.</p>
              </div>

              <form onSubmit={handleSubmit} noValidate>
                <fieldset className="fieldset">
                  <legend>Personal details</legend>
                  <Field label="Full name" name="name" autoComplete="name"
                    value={form.name} error={errors.name} onChange={handleChange} />
                  <Field label="Email address" name="email" type="email" autoComplete="email"
                    value={form.email} error={errors.email} onChange={handleChange} />
                  <Field label="Egyptian phone number" name="phone" type="tel" autoComplete="tel"
                    hint="For example 01012345678 or +201012345678."
                    value={form.phone} error={errors.phone} onChange={handleChange} />
                </fieldset>

                <fieldset className="fieldset">
                  <legend>Account security</legend>
                  <Field label="Password" name="password" className="has-toggle"
                    type={showPassword ? 'text' : 'password'} autoComplete="new-password"
                    hint="At least 12 characters. Avoid common or number-only passwords."
                    value={form.password} error={errors.password} onChange={handleChange}>
                    <button type="button" className="toggle-password"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      onClick={() => setShowPassword(!showPassword)}>
                      {showPassword ? '🙈' : '👁'}
                    </button>
                  </Field>
                </fieldset>

                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? 'Creating account…' : 'Create Account'}
                </button>
              </form>

              <div className="secondary-action">
                Already have an account? <Link to="/login" className="link-primary">Log In</Link>
              </div>
            </>
          )}
        </section>
      </main>
    </div>
  )
}
