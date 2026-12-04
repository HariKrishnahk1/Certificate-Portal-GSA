import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  ArrowRight,
  Award,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
} from 'lucide-react'
import { apiRequest, setAdminSession, setStudentSession } from '../api/client'

export default function HomePage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [requiresPassword, setRequiresPassword] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleEmailChange = (value) => {
    setEmail(value)
    if (requiresPassword) {
      setRequiresPassword(false)
      setPassword('')
      setError('')
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    const trimmed = email.trim()
    if (!trimmed) {
      setError('Please enter your registered email address.')
      return
    }
    if (requiresPassword && !password) {
      setError('Please enter your password to continue.')
      return
    }

    setLoading(true)
    try {
      const data = await apiRequest('/api/portal/login', {
        method: 'POST',
        body: {
          email: trimmed,
          password: requiresPassword ? password : null,
        },
      })

      if (data.status === 'password_required') {
        setRequiresPassword(true)
        return
      }

      if (data.role === 'admin') {
        setAdminSession(data.access_token, data.admin)
        navigate('/admin/dashboard')
        return
      }

      if (data.role === 'student') {
        setStudentSession(data)
        navigate('/student/dashboard')
      }
    } catch (err) {
      setError(
        err.message ||
          'Invalid Email ID. Your email is not registered for any certificate.'
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="relative min-h-screen overflow-hidden bg-gradient-to-br from-slate-50 via-blue-50/50 to-indigo-50/70">
      {/* Subtle decorative background accents */}
      <div className="pointer-events-none absolute -top-40 right-0 h-96 w-96 rounded-full bg-blue-200/30 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-40 left-0 h-96 w-96 rounded-full bg-indigo-200/30 blur-3xl" />

      {/* Minimal Header */}
      <header className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm">
            <Award className="h-5 w-5" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-slate-800">
            Dual Admin Certificate Portal
          </span>
        </div>
      </header>

      {/* Single Unified Login Card */}
      <main className="relative z-10 mx-auto flex min-h-[calc(100vh-88px)] max-w-xl flex-col items-center justify-center px-4 pb-16">
        <div className="w-full rounded-3xl border border-white/80 bg-white/90 p-7 shadow-xl shadow-blue-900/5 backdrop-blur-md sm:p-10">
          <div className="mb-7 text-center">
            <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-md shadow-blue-600/20">
              <Award className="h-7 w-7" />
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Certificate Download Portal
            </h1>
            <p className="mt-2 text-sm text-slate-600 sm:text-base">
              Access and download your verified certificates.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="portal-email"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500"
              >
                Email Address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400" />
                <input
                  id="portal-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => handleEmailChange(e.target.value)}
                  placeholder="Enter your mail id"
                  className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-3.5 pl-11 pr-4 text-sm text-slate-900 placeholder-slate-400 transition focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-4 focus:ring-blue-500/15"
                />
              </div>
            </div>

            {requiresPassword && (
              <div>
                <label
                  htmlFor="portal-password"
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500"
                >
                  Password
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400" />
                  <input
                    id="portal-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    autoFocus
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-3.5 pl-11 pr-11 text-sm text-slate-900 placeholder-slate-400 transition focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-4 focus:ring-blue-500/15"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    aria-label="Toggle password visibility"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>
            )}

            {error && (
              <div
                role="alert"
                className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-3 text-sm text-rose-700"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 px-5 py-3.5 text-sm font-semibold text-white shadow-md shadow-blue-600/20 transition hover:from-blue-700 hover:to-indigo-700 focus:outline-none focus:ring-4 focus:ring-blue-500/25 disabled:opacity-60"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  {requiresPassword ? 'Signing In...' : 'Verifying Email...'}
                </>
              ) : (
                <>
                  {requiresPassword ? 'Sign In' : 'Login'}
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          <p className="mt-6 text-center text-xs text-slate-400">
            {requiresPassword
              ? 'Password required for this account. Edit the email above to switch accounts.'
              : 'Enter your registered email address to access your certificates.'}
          </p>
        </div>

        <p className="mt-6 text-center text-xs font-medium text-slate-500">
          © Created and developed by HK😉
        </p>
      </main>
    </div>
  )
}
