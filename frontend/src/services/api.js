import axios from 'axios'
import { translateRuntime } from '../i18n'
import { clearAuthSession, getAccessToken } from '../utils/tokenStorage'

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '')

let unauthorizedListener = null
let forbiddenListener = null

export function registerAuthCallbacks({ onUnauthorized, onForbidden } = {}) {
  unauthorizedListener = typeof onUnauthorized === 'function' ? onUnauthorized : null
  forbiddenListener = typeof onForbidden === 'function' ? onForbidden : null
}

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
  headers: {
    Accept: 'application/json',
  },
})

api.interceptors.request.use(
  (config) => {
    const token = getAccessToken()
    if (token) {
      config.headers = config.headers || {}
      config.headers.Authorization = `Bearer ${token}`
    }

    // Preserve browser-generated multipart/form-data boundary on file uploads
    if (config.data instanceof FormData && config.headers) {
      delete config.headers['Content-Type']
    }

    return config
  },
  (error) => Promise.reject(error)
)

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (!error.response) {
      error.isNetworkError = true
      error.friendlyMessage = translateRuntime('errors.network')
      return Promise.reject(error)
    }

    const { status } = error.response
    const requestUrl = error.config?.url || ''
    const isAuthCredentialEndpoint =
      requestUrl.includes('/auth/login') || requestUrl.includes('/auth/register')

    if (status === 401 && !isAuthCredentialEndpoint) {
      clearAuthSession()
      if (unauthorizedListener) {
        unauthorizedListener(error)
      }
    }

    if (status === 403) {
      error.isForbidden = true
      error.friendlyMessage = error.response.data?.detail || translateRuntime('errors.generic')
      if (forbiddenListener) {
        forbiddenListener(error)
      }
    }

    return Promise.reject(error)
  }
)

export default api
