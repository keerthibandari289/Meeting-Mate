import axios from 'axios'
import { translateRuntime } from '../i18n'

function resolveFallback(fallbackMessage) {
  if (!fallbackMessage) return translateRuntime('errors.generic')
  return translateRuntime(fallbackMessage, { defaultValue: fallbackMessage })
}

/**
 * Normalizes Axios / FastAPI error responses into predictable UI-friendly objects.
 */
export function parseApiError(error, fallbackMessage = 'errors.generic') {
  const resolvedFallback = resolveFallback(fallbackMessage)
  if (!error) {
    return {
      message: resolvedFallback,
      status: null,
      errorType: 'UnknownError',
      isCancelled: false,
      isTimeout: false,
      isNetworkError: false,
      isUnauthorized: false,
      isForbidden: false,
    }
  }

  if (axios.isCancel(error) || error.code === 'ERR_CANCELED') {
    return {
      message: translateRuntime('errors.cancelled'),
      status: null,
      errorType: 'Cancelled',
      isCancelled: true,
      isTimeout: false,
      isNetworkError: false,
      isUnauthorized: false,
      isForbidden: false,
    }
  }

  if (error.code === 'ECONNABORTED' || String(error.message || '').toLowerCase().includes('timeout')) {
    return {
      message: translateRuntime('errors.timeout'),
      status: null,
      errorType: 'TimeoutError',
      isCancelled: false,
      isTimeout: true,
      isNetworkError: true,
      isUnauthorized: false,
      isForbidden: false,
    }
  }

  if (error.isNetworkError || !error.response) {
    return {
      message: error.friendlyMessage || translateRuntime('errors.network'),
      status: null,
      errorType: 'NetworkError',
      isCancelled: false,
      isTimeout: false,
      isNetworkError: true,
      isUnauthorized: false,
      isForbidden: false,
    }
  }

  const { status, data } = error.response
  let detail = resolvedFallback

  if (typeof data?.detail === 'string' && data.detail.trim()) {
    detail = data.detail.trim()
  } else if (Array.isArray(data?.detail) && data.detail.length > 0) {
    // FastAPI / Pydantic 422 validation errors return a list of field errors
    detail = data.detail
      .map((item) => {
        const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : null
        return field && field !== 'body' ? `${field}: ${item.msg}` : item.msg
      })
      .filter(Boolean)
      .join(' • ')
  } else if (error.friendlyMessage) {
    detail = error.friendlyMessage
  }

  return {
    message: detail,
    status,
    errorType: data?.error_type || 'ApiError',
    isCancelled: false,
    isTimeout: false,
    isNetworkError: false,
    isUnauthorized: status === 401,
    isForbidden: status === 403,
  }
}
