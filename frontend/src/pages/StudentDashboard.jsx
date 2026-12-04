import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  Award,
  Download,
  FolderArchive,
  Loader2,
  LogOut,
  Mail,
  UserCheck,
} from 'lucide-react'
import {
  apiRequest,
  clearStudentSession,
  fetchAuthenticatedBlob,
  getStoredStudentSession,
  getStudentToken,
  triggerDownload,
} from '../api/client'

export default function StudentDashboard() {
  const navigate = useNavigate()
  const token = getStudentToken()
  const [sessionData, setSessionData] = useState(() => getStoredStudentSession())
  const [previewUrls, setPreviewUrls] = useState({})
  const [loadingList, setLoadingList] = useState(true)
  const [downloadingId, setDownloadingId] = useState(null)
  const [downloadingAll, setDownloadingAll] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function refreshCertificates() {
      try {
        const fresh = await apiRequest('/api/student/certificates', { token })
        if (!active) return
        setSessionData((prev) => ({ ...(prev || {}), ...fresh }))
      } catch (err) {
        if (!active) return
        if (err.status === 401 || err.status === 404) {
          clearStudentSession()
          navigate('/', { replace: true })
          return
        }
        setError(err.message)
      } finally {
        if (active) setLoadingList(false)
      }
    }
    refreshCertificates()
    return () => {
      active = false
    }
  }, [token, navigate])

  useEffect(() => {
    let active = true
    const certs = sessionData?.certificates || []
    if (!certs.length) return

    const createdUrls = []
    async function loadPreviews() {
      const nextMap = {}
      await Promise.all(
        certs.map(async (cert) => {
          try {
            const { blob } = await fetchAuthenticatedBlob(
              `/api/student/certificates/${cert.admin_id}/preview`,
              { token }
            )
            const url = URL.createObjectURL(blob)
            createdUrls.push(url)
            nextMap[cert.admin_id] = url
          } catch {
            // fallback handled in UI
          }
        })
      )
      if (active) {
        setPreviewUrls(nextMap)
      }
    }
    loadPreviews()

    return () => {
      active = false
      createdUrls.forEach((u) => URL.revokeObjectURL(u))
    }
  }, [sessionData?.certificates, token])

  const handleDownloadSingle = async (cert) => {
    setDownloadingId(cert.admin_id)
    setError('')
    try {
      const { blob, filename } = await fetchAuthenticatedBlob(
        `/api/student/certificates/${cert.admin_id}/download`,
        { token }
      )
      triggerDownload(blob, filename || cert.filename)
    } catch (err) {
      setError(err.message || 'Failed to download certificate.')
    } finally {
      setDownloadingId(null)
    }
  }

  const handleDownloadAll = async () => {
    setDownloadingAll(true)
    setError('')
    try {
      const { blob, filename } = await fetchAuthenticatedBlob(
        '/api/student/certificates/download-all',
        { token }
      )
      triggerDownload(blob, filename || 'All_Certificates.zip')
    } catch (err) {
      setError(err.message || 'Failed to download certificates ZIP.')
    } finally {
      setDownloadingAll(false)
    }
  }

  const handleLogout = async () => {
    try {
      await apiRequest('/api/student/logout', { method: 'POST', token })
    } catch {
      // ignore
    }
    clearStudentSession()
    navigate('/')
  }

  const certificates = sessionData?.certificates || []
  const warnings = sessionData?.warnings || []

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-blue-50/40">
      {/* Header */}
      <header className="border-b border-slate-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm">
              <Award className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900">Certificate Portal</p>
              <p className="text-xs text-slate-500">Verified Student Access</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600 sm:inline-flex">
              <Mail className="h-3.5 w-3.5 text-blue-600" />
              {sessionData?.student_email}
            </span>
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        {/* Welcome Banner */}
        <div className="mb-8 flex flex-col justify-between gap-4 rounded-2xl border border-blue-100 bg-white p-6 shadow-sm sm:flex-row sm:items-center">
          <div>
            <div className="mb-1 inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-blue-600">
              <UserCheck className="h-4 w-4" />
              Verified Certificate Holder
            </div>
            <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl">
              Welcome, {sessionData?.display_name || 'Student'}!
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Your available certificates ({certificates.length}) are ready to preview and download as high-resolution PDFs.
            </p>
          </div>

          {certificates.length > 1 && (
            <button
              onClick={handleDownloadAll}
              disabled={downloadingAll}
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-md shadow-blue-600/20 transition hover:from-blue-700 hover:to-indigo-700 disabled:opacity-60"
            >
              {downloadingAll ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <FolderArchive className="h-4 w-4" />
              )}
              Download All Certificates (ZIP)
            </button>
          )}
        </div>

        {warnings.map((w, idx) => (
          <div
            key={idx}
            className="mb-6 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{w}</span>
          </div>
        ))}

        {error && (
          <div className="mb-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {loadingList && !certificates.length ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 className="h-8 w-8 animate-spin text-blue-600" />
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {certificates.map((cert) => (
              <div
                key={cert.admin_id}
                className="flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:shadow-md"
              >
                <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wider text-blue-600">
                      Issued By: {cert.issued_by}
                    </p>
                    <p className="text-sm font-semibold text-slate-900">
                      {cert.student_name}
                    </p>
                  </div>
                  <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 border border-emerald-200">
                    Verified PDF
                  </span>
                </div>

                {/* Live Certificate Preview */}
                <div className="flex flex-1 items-center justify-center bg-slate-100/70 p-4">
                  {previewUrls[cert.admin_id] ? (
                    <img
                      src={previewUrls[cert.admin_id]}
                      alt={`Certificate issued by ${cert.issued_by}`}
                      className="max-h-80 w-auto rounded-lg border border-slate-200 object-contain shadow-sm"
                    />
                  ) : (
                    <div className="flex h-56 w-full items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white text-xs text-slate-400">
                      <Loader2 className="mr-2 h-4 w-4 animate-spin text-blue-500" />
                      Generating preview...
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-between gap-3 border-t border-slate-100 px-5 py-4">
                  <span className="truncate text-xs text-slate-500" title={cert.filename}>
                    {cert.filename}
                  </span>
                  <button
                    onClick={() => handleDownloadSingle(cert)}
                    disabled={downloadingId === cert.admin_id}
                    className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-60"
                  >
                    {downloadingId === cert.admin_id ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Download className="h-4 w-4" />
                    )}
                    Download Certificate
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  )
}
