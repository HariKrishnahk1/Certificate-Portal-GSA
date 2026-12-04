import React, { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  CheckCircle2,
  Copy,
  Database,
  ExternalLink,
  FileImage,
  Loader2,
  LogOut,
  RefreshCw,
  ShieldCheck,
  Table2,
  Upload,
  Users,
  Wifi,
  WifiOff,
} from 'lucide-react'
import {
  apiRequest,
  clearAdminSession,
  fetchAuthenticatedBlob,
  getAdminToken,
  getStoredAdminProfile,
  triggerDownload,
} from '../api/client'
import CertificateEditor from '../components/CertificateEditor'
import StatusBadge from '../components/StatusBadge'

export default function AdminDashboard() {
  const navigate = useNavigate()
  const token = getAdminToken()
  const [adminProfile, setAdminProfile] = useState(() => getStoredAdminProfile())
  const [config, setConfig] = useState(null)
  const [editorState, setEditorState] = useState({
    name_position_x: 100,
    name_position_y: 200,
    name_box_width: 600,
    font_size: 48,
    font_family: 'Playfair Display',
    font_weight: 'bold',
    font_color: '#1e293b',
    text_alignment: 'center',
  })
  const [hasUnsavedEditor, setHasUnsavedEditor] = useState(false)

  const [spreadsheetUrl, setSpreadsheetUrl] = useState('')
  const [worksheetName, setWorksheetName] = useState('')
  const [serviceAccountEmail, setServiceAccountEmail] = useState(null)
  const [copiedEmail, setCopiedEmail] = useState(false)

  const [syncResult, setSyncResult] = useState(null)
  const [syncTab, setSyncTab] = useState('valid')
  const [fonts, setFonts] = useState([])
  const [templatePreviewUrl, setTemplatePreviewUrl] = useState(null)

  const [loadingPage, setLoadingPage] = useState(true)
  const [testingSheet, setTestingSheet] = useState(false)
  const [savingSheet, setSavingSheet] = useState(false)
  const [uploadingTemplate, setUploadingTemplate] = useState(false)
  const [savingConfig, setSavingConfig] = useState(false)
  const [testingCert, setTestingCert] = useState(false)
  const [toast, setToast] = useState(null)

  const showToast = (type, message) => {
    setToast({ type, message })
    setTimeout(() => {
      setToast((curr) => (curr?.message === message ? null : curr))
    }, 5000)
  }

  const loadTemplatePreview = useCallback(async () => {
    try {
      const { blob } = await fetchAuthenticatedBlob('/api/admin/template/preview', {
        token,
      })
      const url = URL.createObjectURL(blob)
      setTemplatePreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev)
        return url
      })
    } catch {
      setTemplatePreviewUrl(null)
    }
  }, [token])

  useEffect(() => {
    let active = true
    async function bootstrap() {
      try {
        const [me, cfg, fontRes, saRes] = await Promise.all([
          apiRequest('/api/auth/admin/me', { token }),
          apiRequest('/api/admin/config', { token }),
          apiRequest('/api/admin/fonts', { token }),
          apiRequest('/api/admin/service-account-info', { token }),
        ])
        if (!active) return
        setAdminProfile(me)
        setConfig(cfg)
        setSpreadsheetUrl(cfg.spreadsheet_url || '')
        setWorksheetName(cfg.worksheet_name || '')
        setEditorState({
          name_position_x: cfg.name_position_x,
          name_position_y: cfg.name_position_y,
          name_box_width: cfg.name_box_width,
          font_size: cfg.font_size,
          font_family: cfg.font_family,
          font_weight: cfg.font_weight,
          font_color: cfg.font_color,
          text_alignment: cfg.text_alignment,
        })
        setFonts(fontRes.fonts || [])
        setServiceAccountEmail(saRes.service_account_email || null)

        if (cfg.has_template) {
          await loadTemplatePreview()
        }
        if (cfg.spreadsheet_id) {
          const sync = await apiRequest('/api/admin/sheet/refresh', {
            method: 'POST',
            token,
          })
          if (active) setSyncResult(sync)
        }
      } catch (err) {
        if (err.status === 401) {
          clearAdminSession()
          navigate('/', { replace: true })
          return
        }
        showToast('error', err.message || 'Failed to load dashboard.')
      } finally {
        if (active) setLoadingPage(false)
      }
    }
    bootstrap()
    return () => {
      active = false
    }
  }, [token, navigate, loadTemplatePreview])

  const handleLogout = async () => {
    try {
      await apiRequest('/api/auth/admin/logout', { method: 'POST', token })
    } catch {
      // ignore
    }
    clearAdminSession()
    navigate('/')
  }

  const handleTestSheet = async () => {
    if (!spreadsheetUrl.trim()) {
      showToast('error', 'Please enter a Google Spreadsheet URL or ID first.')
      return
    }
    setTestingSheet(true)
    try {
      const res = await apiRequest('/api/admin/sheet/test', {
        method: 'POST',
        token,
        body: {
          spreadsheet_url_or_id: spreadsheetUrl.trim(),
          worksheet_name: worksheetName.trim() || null,
        },
      })
      setSyncResult(res)
      if (res.connected) {
        showToast('success', `Connected! Loaded ${res.valid_count} valid students.`)
      } else {
        showToast('error', res.error_message || 'Connection test failed.')
      }
    } catch (err) {
      showToast('error', err.message)
    } finally {
      setTestingSheet(false)
    }
  }

  const handleSaveSheet = async (e) => {
    e.preventDefault()
    if (!spreadsheetUrl.trim()) {
      showToast('error', 'Google Spreadsheet URL or ID is required.')
      return
    }
    setSavingSheet(true)
    try {
      const res = await apiRequest('/api/admin/sheet-config', {
        method: 'PUT',
        token,
        body: {
          spreadsheet_url_or_id: spreadsheetUrl.trim(),
          worksheet_name: worksheetName.trim() || null,
        },
      })
      setConfig(res.config)
      setSyncResult(res.sync)
      if (res.sync?.connected) {
        showToast('success', 'Google Sheet saved and synced live!')
      } else {
        showToast('error', res.sync?.error_message || 'Sheet saved, but sync failed.')
      }
    } catch (err) {
      showToast('error', err.message)
    } finally {
      setSavingSheet(false)
    }
  }

  const handleRefreshSheet = async () => {
    setTestingSheet(true)
    try {
      const res = await apiRequest('/api/admin/sheet/refresh', {
        method: 'POST',
        token,
      })
      setSyncResult(res)
      if (res.connected) {
        showToast('success', `Refreshed live data (${res.valid_count} valid records).`)
      } else {
        showToast('error', res.error_message || 'Refresh failed.')
      }
    } catch (err) {
      showToast('error', err.message)
    } finally {
      setTestingSheet(false)
    }
  }

  const handleTemplateUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploadingTemplate(true)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const updated = await apiRequest('/api/admin/template', {
        method: 'POST',
        token,
        body: formData,
        isFormData: true,
      })
      setConfig(updated)
      setEditorState({
        name_position_x: updated.name_position_x,
        name_position_y: updated.name_position_y,
        name_box_width: updated.name_box_width,
        font_size: updated.font_size,
        font_family: updated.font_family,
        font_weight: updated.font_weight,
        font_color: updated.font_color,
        text_alignment: updated.text_alignment,
      })
      setHasUnsavedEditor(true)
      await loadTemplatePreview()
      showToast(
        'success',
        'Template uploaded! Adjust the name position below and click Save & Publish Configuration.'
      )
    } catch (err) {
      showToast('error', err.message || 'Failed to upload template.')
    } finally {
      setUploadingTemplate(false)
      e.target.value = ''
    }
  }

  const handleEditorChange = (nextState) => {
    setEditorState(nextState)
    setHasUnsavedEditor(true)
  }

  const handleSaveEditorConfig = async () => {
    setSavingConfig(true)
    try {
      const updated = await apiRequest('/api/admin/config', {
        method: 'PUT',
        token,
        body: {
          spreadsheet_url_or_id: spreadsheetUrl.trim() || null,
          worksheet_name: worksheetName.trim() || null,
          ...editorState,
          publish: true,
        },
      })
      setConfig(updated)
      setHasUnsavedEditor(false)
      showToast('success', 'Configuration saved & published! Students can now download this certificate.')
    } catch (err) {
      showToast('error', err.message || 'Failed to save configuration.')
    } finally {
      setSavingConfig(false)
    }
  }

  const handleTestCertificatePreview = async (sampleName) => {
    setTestingCert(true)
    try {
      const { blob } = await fetchAuthenticatedBlob('/api/admin/test-certificate', {
        method: 'POST',
        token,
        body: {
          sample_name: sampleName,
          ...editorState,
        },
      })
      return URL.createObjectURL(blob)
    } catch (err) {
      showToast('error', err.message || 'Failed to generate test preview.')
      return null
    } finally {
      setTestingCert(false)
    }
  }

  const handleDownloadTestPdf = async (sampleName) => {
    setTestingCert(true)
    try {
      const { blob, filename } = await fetchAuthenticatedBlob(
        '/api/admin/test-certificate/pdf',
        {
          method: 'POST',
          token,
          body: {
            sample_name: sampleName,
            ...editorState,
          },
        }
      )
      triggerDownload(blob, filename || 'Test_Certificate.pdf')
    } catch (err) {
      showToast('error', err.message || 'Failed to generate test PDF.')
    } finally {
      setTestingCert(false)
    }
  }

  const copyServiceAccountEmail = () => {
    if (!serviceAccountEmail) return
    navigator.clipboard.writeText(serviceAccountEmail)
    setCopiedEmail(true)
    setTimeout(() => setCopiedEmail(false), 2000)
  }

  if (loadingPage) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-8 w-8 animate-spin text-blue-600" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50 pb-16">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold text-slate-900 sm:text-lg">
                  Welcome, {adminProfile?.name || config?.admin_name}
                </h1>
                {config?.configuration_status === 'published' ? (
                  <StatusBadge variant="green" icon={CheckCircle2}>
                    Published
                  </StatusBadge>
                ) : (
                  <StatusBadge variant="amber" icon={AlertCircle}>
                    Draft (Not Published)
                  </StatusBadge>
                )}
              </div>
              <p className="text-xs text-slate-500">
                Isolated Admin Workspace · {adminProfile?.email}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Student Portal
            </Link>
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </div>
      </header>

      {/* Toast Notification */}
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 max-w-md">
          <div
            className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm shadow-lg ${
              toast.type === 'success'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : 'border-rose-200 bg-rose-50 text-rose-800'
            }`}
          >
            {toast.type === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <span>{toast.message}</span>
          </div>
        </div>
      )}

      <main className="mx-auto mt-6 max-w-7xl space-y-8 px-4 sm:px-6">
        {/* Readiness Checklist Banner */}
        <div
          className={`rounded-2xl border p-4 shadow-sm ${
            config?.spreadsheet_id && config?.has_template && config?.configuration_status === 'published'
              ? 'border-emerald-200 bg-emerald-50/70 text-emerald-900'
              : 'border-amber-200 bg-amber-50/80 text-amber-900'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs sm:text-sm">
              {config?.spreadsheet_id && config?.has_template && config?.configuration_status === 'published' ? (
                <span className="font-semibold">
                  Live &amp; Published: Students registered in your Google Sheet can now view and download your certificate.
                </span>
              ) : (
                <span className="font-semibold">
                  Complete all 3 steps below so your certificate appears to students:
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-medium">
              <span className={`rounded-full px-2.5 py-1 ${config?.spreadsheet_id ? 'bg-emerald-100 text-emerald-800' : 'bg-white text-slate-600 border border-slate-200'}`}>
                {config?.spreadsheet_id ? '✓' : '1.'} Sheet Saved
              </span>
              <span className={`rounded-full px-2.5 py-1 ${config?.has_template ? 'bg-emerald-100 text-emerald-800' : 'bg-white text-slate-600 border border-slate-200'}`}>
                {config?.has_template ? '✓' : '2.'} Template Uploaded
              </span>
              <span className={`rounded-full px-2.5 py-1 ${config?.configuration_status === 'published' ? 'bg-emerald-100 text-emerald-800' : 'bg-white text-amber-800 border border-amber-300'}`}>
                {config?.configuration_status === 'published' ? '✓ Published' : '3. Click Save & Publish'}
              </span>
            </div>
          </div>
        </div>

        {/* SECTION A: Live Google Spreadsheet Configuration */}
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <Database className="h-5 w-5 text-blue-600" />
                <h2 className="text-lg font-bold text-slate-900">
                  1. Live Google Spreadsheet Configuration
                </h2>
              </div>
              <p className="mt-1 text-sm text-slate-500">
                Connect your own Google Sheet containing <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-semibold">Name</code> and{' '}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-semibold">Email</code> columns. Updates sync live automatically.
              </p>
            </div>

            {syncResult?.connected ? (
              <StatusBadge variant="green" icon={Wifi}>
                Connected{syncResult.spreadsheet_title ? `: ${syncResult.spreadsheet_title}` : ''}
              </StatusBadge>
            ) : (
              <StatusBadge variant="slate" icon={WifiOff}>
                {syncResult?.error_message ? 'Connection Error' : 'Not Connected'}
              </StatusBadge>
            )}
          </div>

          {/* Google Sheet Sharing Instructions */}
          <div className="mb-5 rounded-xl border border-blue-100 bg-blue-50/70 p-4 text-xs text-blue-900">
            {serviceAccountEmail ? (
              <>
                <p className="font-semibold">
                  Share your Google Sheet (Viewer access) with the Service Account email:
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <code className="rounded-lg border border-blue-200 bg-white px-3 py-1.5 font-mono text-xs text-slate-800">
                    {serviceAccountEmail}
                  </code>
                  <button
                    type="button"
                    onClick={copyServiceAccountEmail}
                    className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                  >
                    <Copy className="h-3.5 w-3.5" />
                    {copiedEmail ? 'Copied!' : 'Copy Email'}
                  </button>
                </div>
              </>
            ) : (
              <div>
                <p className="font-semibold text-blue-900">
                  Quick Live Sync (No Google Cloud Setup Required):
                </p>
                <p className="mt-1 text-blue-800">
                  In your Google Sheet, click <strong>Share → General access → Anyone with the link (Viewer)</strong>, then paste your Google Sheet URL below.
                </p>
              </div>
            )}
          </div>

          <form onSubmit={handleSaveSheet} className="grid grid-cols-1 gap-4 md:grid-cols-12">
            <div className="md:col-span-6">
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Google Spreadsheet URL or ID
              </label>
              <input
                type="text"
                value={spreadsheetUrl}
                onChange={(e) => setSpreadsheetUrl(e.target.value)}
                placeholder="https://docs.google.com/spreadsheets/d/..."
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
              />
            </div>

            <div className="md:col-span-3">
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Worksheet / Tab Name (Optional)
              </label>
              <input
                type="text"
                value={worksheetName}
                onChange={(e) => setWorksheetName(e.target.value)}
                placeholder="Default: first tab"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
              />
            </div>

            <div className="flex flex-wrap items-end gap-2 md:col-span-3">
              <button
                type="button"
                onClick={handleTestSheet}
                disabled={testingSheet}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
              >
                {testingSheet ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Wifi className="h-3.5 w-3.5" />}
                Test
              </button>
              <button
                type="submit"
                disabled={savingSheet}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
              >
                {savingSheet ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                Save Sheet
              </button>
              <button
                type="button"
                onClick={handleRefreshSheet}
                disabled={testingSheet || !config?.spreadsheet_id}
                title="Refresh Data from Live Sheet"
                className="inline-flex items-center justify-center rounded-xl border border-slate-300 bg-white p-2.5 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <RefreshCw className={`h-4 w-4 ${testingSheet ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </form>

          {syncResult?.error_message && (
            <div className="mt-4 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{syncResult.error_message}</span>
            </div>
          )}

          {/* Student Records Summary & Preview */}
          {syncResult?.connected && (
            <div className="mt-6 space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                  <p className="text-xs font-medium text-slate-500">Total Non-Empty Rows</p>
                  <p className="mt-1 text-2xl font-bold text-slate-900">{syncResult.total_rows_read}</p>
                </div>
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5">
                  <p className="text-xs font-medium text-emerald-700">Valid Registered Students</p>
                  <p className="mt-1 text-2xl font-bold text-emerald-800">{syncResult.valid_count}</p>
                </div>
                <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-3.5">
                  <p className="text-xs font-medium text-rose-700">Invalid Records</p>
                  <p className="mt-1 text-2xl font-bold text-rose-800">{syncResult.invalid_count}</p>
                </div>
                <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5">
                  <p className="text-xs font-medium text-amber-700">Duplicate Emails</p>
                  <p className="mt-1 text-2xl font-bold text-amber-800">{syncResult.duplicate_count}</p>
                </div>
              </div>

              {/* Tabs */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2">
                <div className="flex gap-2">
                  {[
                    { key: 'valid', label: `Valid Students (${syncResult.valid_count})`, icon: Users },
                    { key: 'invalid', label: `Invalid (${syncResult.invalid_count})`, icon: AlertCircle },
                    { key: 'duplicates', label: `Duplicates (${syncResult.duplicate_count})`, icon: Table2 },
                  ].map(({ key, label, icon: Icon }) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setSyncTab(key)}
                      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                        syncTab === key
                          ? 'bg-blue-600 text-white'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      {label}
                    </button>
                  ))}
                </div>
                <span className="text-xs text-slate-400">
                  Tab: <strong className="text-slate-600">{syncResult.worksheet_name}</strong>
                </span>
              </div>

              <div className="max-h-64 overflow-auto rounded-xl border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="sticky top-0 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Row</th>
                      <th className="px-4 py-2.5">Name</th>
                      <th className="px-4 py-2.5">Normalized Email</th>
                      {syncTab !== 'valid' && <th className="px-4 py-2.5">Details</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {syncTab === 'valid' &&
                      (syncResult.valid_records.length ? (
                        syncResult.valid_records.map((r) => (
                          <tr key={r.row_number} className="hover:bg-slate-50">
                            <td className="px-4 py-2 text-xs text-slate-400">{r.row_number}</td>
                            <td className="px-4 py-2 font-medium text-slate-800">{r.name}</td>
                            <td className="px-4 py-2 text-slate-600">{r.email}</td>
                          </tr>
                        ))
                      ) : (
                        <tr>
                          <td colSpan={3} className="px-4 py-6 text-center text-xs text-slate-400">
                            No valid student records found.
                          </td>
                        </tr>
                      ))}

                    {syncTab === 'invalid' &&
                      (syncResult.invalid_records.length ? (
                        syncResult.invalid_records.map((r) => (
                          <tr key={r.row_number} className="bg-rose-50/30">
                            <td className="px-4 py-2 text-xs text-slate-500">{r.row_number}</td>
                            <td className="px-4 py-2 text-slate-800">{r.name || '—'}</td>
                            <td className="px-4 py-2 text-slate-600">{r.email || '—'}</td>
                            <td className="px-4 py-2 text-xs font-medium text-rose-700">{r.reason}</td>
                          </tr>
                        ))
                      ) : (
                        <tr>
                          <td colSpan={4} className="px-4 py-6 text-center text-xs text-slate-400">
                            No invalid records detected.
                          </td>
                        </tr>
                      ))}

                    {syncTab === 'duplicates' &&
                      (syncResult.duplicate_records.length ? (
                        syncResult.duplicate_records.map((r) => (
                          <tr key={r.row_number} className="bg-amber-50/30">
                            <td className="px-4 py-2 text-xs text-slate-500">{r.row_number}</td>
                            <td className="px-4 py-2 text-slate-800">{r.name}</td>
                            <td className="px-4 py-2 text-slate-600">{r.email}</td>
                            <td className="px-4 py-2 text-xs font-medium text-amber-700">
                              Duplicate of row {r.first_row}
                            </td>
                          </tr>
                        ))
                      ) : (
                        <tr>
                          <td colSpan={4} className="px-4 py-6 text-center text-xs text-slate-400">
                            No duplicate email entries found.
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>

        {/* SECTION B: Certificate Template Upload */}
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <FileImage className="h-5 w-5 text-blue-600" />
                <h2 className="text-lg font-bold text-slate-900">
                  2. Certificate Template Upload
                </h2>
              </div>
              <p className="mt-1 text-sm text-slate-500">
                Upload your independent certificate template (PNG, JPG, JPEG, or PDF up to 10 MB). Original quality and dimensions are preserved.
              </p>
            </div>

            {config?.has_template && (
              <StatusBadge variant="blue" icon={CheckCircle2}>
                {config.template_path?.split('/').pop()} ({config.template_width} × {config.template_height})
              </StatusBadge>
            )}
          </div>

          <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50/60 px-6 py-7 transition hover:border-blue-400 hover:bg-blue-50/30">
            {uploadingTemplate ? (
              <Loader2 className="mb-2 h-8 w-8 animate-spin text-blue-600" />
            ) : (
              <Upload className="mb-2 h-8 w-8 text-blue-600" />
            )}
            <span className="text-sm font-semibold text-slate-800">
              {uploadingTemplate
                ? 'Uploading & inspecting template...'
                : config?.has_template
                  ? 'Click to replace certificate template'
                  : 'Click to upload certificate template'}
            </span>
            <span className="mt-1 text-xs text-slate-500">
              Supported formats: PNG, JPG, JPEG, PDF
            </span>
            <input
              type="file"
              accept=".png,.jpg,.jpeg,.pdf,image/png,image/jpeg,application/pdf"
              onChange={handleTemplateUpload}
              disabled={uploadingTemplate}
              className="hidden"
            />
          </label>
        </section>

        {/* SECTION C & D & E: Visual Certificate Editor, Testing & Publish */}
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-5">
            <h2 className="text-lg font-bold text-slate-900">
              3. Visual Certificate Name Editor & Testing
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Position the student name on your template, customize typography, run a test preview, and click Save & Publish Configuration.
            </p>
          </div>

          <CertificateEditor
            templatePreviewUrl={templatePreviewUrl}
            templateWidth={config?.template_width}
            templateHeight={config?.template_height}
            fonts={fonts}
            config={editorState}
            onChange={handleEditorChange}
            onSave={handleSaveEditorConfig}
            onTestPreview={handleTestCertificatePreview}
            onDownloadTestPdf={handleDownloadTestPdf}
            saving={savingConfig}
            testing={testingCert}
            hasUnsavedChanges={hasUnsavedEditor}
          />
        </section>
      </main>
    </div>
  )
}
