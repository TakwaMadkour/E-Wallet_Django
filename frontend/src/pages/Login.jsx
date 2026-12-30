import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import './Login.css'
import { errorMessage } from '../utils'

export default function Login() {
  const { user, login } = useAuth()
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  if (user) return <Navigate to="/" replace />

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    if (!identifier.trim() || !password) {
      setError('Enter your email or phone number and your password.')
      return
    }
    setSubmitting(true)
    try {
      await login(identifier.trim(), password, remember)
    } catch (err) {
      setError(errorMessage(err))
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-page login-page">
      <header className="mobile-brand">
        <span className="brand-name">VaultPay</span>
      </header>

      <main className="auth-container">
        <section className="auth-card">
          <aside className="auth-illustration" aria-hidden="true">
            <div className="illustration-top">
              <div className="illustration-brand">VaultPay</div>
              <h2 className="illustration-title">Secure access to your digital wallet.</h2>
              <p className="illustration-subtitle">
                Manage balances, transfers, and account controls in one place.
              </p>
            </div>
          </aside>

          <div className="auth-form-panel">
            <div className="form-header">
              <h1 className="form-title">Welcome back</h1>
              <p className="form-subtitle">Sign in to access your customer or admin dashboard.</p>
            </div>

            {error && <div className="alert alert-error is-visible" role="alert">{error}</div>}

            <form onSubmit={handleSubmit} noValidate>
              <div className="field">
                <label htmlFor="identifier">Email address or phone number</label>
                <div className="input-wrap">
                  <input
                    id="identifier"
                    style={{ paddingLeft: 14 }}
                    autoComplete="username"
                    placeholder="you@example.com or 01012345678"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                  />
                </div>
              </div>

              <div className="field">
                <label htmlFor="password">Password</label>
                <div className="input-wrap">
                  <input
                    id="password"
                    className="has-toggle"
                    style={{ paddingLeft: 14 }}
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <button
                    type="button"
                    className="toggle-password"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    onClick={() => setShowPassword(!showPassword)}
                  >
                    {showPassword ? '🙈' : '👁'}
                  </button>
                </div>
              </div>

              <div className="form-meta">
                <label className="checkbox-label">
                  <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
                  Remember me
                </label>
                <span className="link-disabled">Forgot password?</span>
              </div>

              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Signing in…' : 'Log In'}
              </button>
            </form>

            <div className="secondary-action">
              New to VaultPay? <Link to="/register" className="link-primary">Create Account</Link>
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}
