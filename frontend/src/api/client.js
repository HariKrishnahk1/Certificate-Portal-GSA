const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

const ADMIN_TOKEN_KEY = 'cert_portal_admin_token'
const ADMIN_PROFILE_KEY = 'cert_portal_admin_profile'
const STUDENT_TOKEN_KEY = 'cert_portal_student_token'
const STUDENT_SESSION_KEY = 'cert_portal_student_data'

export function getAdminToken() {
  return sessionStorage.getItem(ADMIN_TOKEN_KEY)
}

export function setAdminSession(token, adminProfile) {
  sessionStorage.setItem(ADMIN_TOKEN_KEY, token)
  sessionStorage.setItem(ADMIN_PROFILE_KEY, JSON.stringify(adminProfile))
}

export function getStoredAdminProfile() {
  try {
    const raw = sessionStorage.getItem(ADMIN_PROFILE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function clearAdminSession() {
  sessionStorage.removeItem(ADMIN_TOKEN_KEY)
  sessionStorage.removeItem(ADMIN_PROFILE_KEY)
}

export function getStudentToken() {
  return sessionStorage.getItem(STUDENT_TOKEN_KEY)
}

export function setStudentSession(data) {
  sessionStorage.setItem(STUDENT_TOKEN_KEY, data.access_token)
  sessionStorage.setItem(STUDENT_SESSION_KEY, JSON.stringify(data))
}

export function getStoredStudentSession() {
  try {
    const raw = sessionStorage.getItem(STUDENT_SESSION_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function clearStudentSession() {
  sessionStorage.removeItem(STUDENT_TOKEN_KEY)
  sessionStorage.removeItem(STUDENT_SESSION_KEY)
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

export async function apiRequest(path, { method = 'GET', body, token, isFormData = false } = {}) {
  const headers = {}
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }
  if (body && !isFormData) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    credentials: 'include',
    body: body ? (isFormData ? body : JSON.stringify(body)) : undefined,
  })

  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const errJson = await res.json()
      if (errJson?.detail) {
        detail = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail)
      }
    } catch {
      // ignore JSON parse error
    }
    throw new ApiError(detail, res.status)
  }

  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return res.json()
  }
  return res
}

export async function fetchAuthenticatedBlob(path, { method = 'GET', body, token } = {}) {
  const headers = {}
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }
  if (body) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    credentials: 'include',
    body: body ? JSON.stringify(body) : undefined,
  })

  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const errJson = await res.json()
      if (errJson?.detail) detail = errJson.detail
    } catch {
      // ignore
    }
    throw new ApiError(detail, res.status)
  }

  const blob = await res.blob()
  const disposition = res.headers.get('content-disposition') || ''
  const match = disposition.match(/filename="?([^";]+)"?/i)
  const filename = match ? match[1] : null
  return { blob, filename }
}

export function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
