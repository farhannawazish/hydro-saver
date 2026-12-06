import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { API_BASE_URL } from '../api'
import { setAdminToken } from '../adminAuth'
import Sidebar from '../components/Sidebar'
import '../App.css'

function AdminPage() {
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleLogin(event) {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      const response = await fetch(`${API_BASE_URL}/admin/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })
      const data = await response.json()
      if (!response.ok) {
        throw new Error(data.detail || 'Admin sign-in failed.')
      }

      setAdminToken(data.access_token)
      navigate('/reports')
    } catch (err) {
      setError(err.message || 'Could not connect to the server.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app">
      <Sidebar />
      <main className="main-content">
        <Link to="/reports" className="back-link">Back to reports</Link>
        <header className="topbar">
          <div>
            <p className="eyebrow">AUTHORIZED ACCESS</p>
            <h1>Administrator sign in</h1>
            <p className="page-subtitle">
              Sign in to review reports and change their status.
            </p>
          </div>
        </header>

        <section className="admin-login-card">
          <div className="section-heading">
            <div>
              <p className="eyebrow">HYDRONIQ ADMIN</p>
              <h2>Manage report status</h2>
            </div>
            <span className="ai-badge">Secure session · 8 hours</span>
          </div>
          <form onSubmit={handleLogin} className="admin-login-form">
            <div className="form-group">
              <label htmlFor="adminUsername">Username</label>
              <input
                id="adminUsername"
                className="form-input"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="adminPassword">Password</label>
              <input
                id="adminPassword"
                className="form-input"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                required
              />
            </div>
            {error && <div className="alert-error" role="alert">{error}</div>}
            <button type="submit" className="primary-button" disabled={loading}>
              {loading ? 'Signing in...' : 'Sign in as administrator'}
            </button>
          </form>
        </section>
        <footer>Hydroniq · Open Infrastructure Platform</footer>
      </main>
    </div>
  )
}

export default AdminPage
