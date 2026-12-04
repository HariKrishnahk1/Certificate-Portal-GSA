import React from 'react'
import { Navigate } from 'react-router-dom'
import { getAdminToken, getStudentToken } from '../api/client'

export function AdminProtectedRoute({ children }) {
  const token = getAdminToken()
  if (!token) {
    return <Navigate to="/" replace />
  }
  return children
}

export function StudentProtectedRoute({ children }) {
  const token = getStudentToken()
  if (!token) {
    return <Navigate to="/" replace />
  }
  return children
}
