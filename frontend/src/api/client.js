const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')

const TOKEN_STORAGE_KEY = 'retainiq_employee_token'
const EMPLOYEE_STORAGE_KEY = 'retainiq_employee_profile'

export class ApiError extends Error {
  constructor(message, status, payload = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

export function getStoredToken() {
  return window.sessionStorage.getItem(TOKEN_STORAGE_KEY) || ''
}

export function getStoredEmployee() {
  try {
    const raw = window.sessionStorage.getItem(EMPLOYEE_STORAGE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function setStoredSession(token, employee) {
  if (token && employee) {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token)
    window.sessionStorage.setItem(EMPLOYEE_STORAGE_KEY, JSON.stringify(employee))
  } else {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY)
    window.sessionStorage.removeItem(EMPLOYEE_STORAGE_KEY)
  }
}

function buildQuery(params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  })
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

function extractErrorMessage(payload, status) {
  if (!payload) return `Request failed with status ${status}`
  if (typeof payload.detail === 'string') return payload.detail
  if (Array.isArray(payload.detail)) {
    return payload.detail
      .map((item) => item?.msg || JSON.stringify(item))
      .join('; ')
  }
  if (typeof payload.message === 'string') return payload.message
  return `Request failed with status ${status}`
}

export async function apiRequest(path, options = {}) {
  const { method = 'GET', body, params, headers = {}, isFormData = false, signal } = options
  const token = getStoredToken()
  const requestHeaders = { ...headers }

  if (!isFormData && body !== undefined && !requestHeaders['Content-Type']) {
    requestHeaders['Content-Type'] = 'application/json'
  }
  if (token && !requestHeaders.Authorization) {
    requestHeaders.Authorization = `Bearer ${token}`
  }

  const url = `${API_BASE_URL}${path}${buildQuery(params)}`
  const response = await fetch(url, {
    method,
    headers: requestHeaders,
    body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
    signal,
  })

  const contentType = response.headers.get('content-type') || ''
  const payload = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : null

  if (!response.ok) {
    throw new ApiError(extractErrorMessage(payload, response.status), response.status, payload)
  }

  return payload
}

export { API_BASE_URL }
