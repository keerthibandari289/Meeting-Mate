/**
 * Centralized browser token storage.
 *
 * Remember Me = true persists tokens in localStorage across browser restarts;
 * Remember Me = false stores tokens in sessionStorage for the current browser session.
 * Both include explicit expiration checks and are wiped cleanly on logout or 401 responses.
 */

const TOKEN_KEY = 'meeting_mate_access_token'
const EXPIRES_AT_KEY = 'meeting_mate_token_expires_at'
const USER_KEY = 'meeting_mate_user'
const LANGUAGE_KEY = 'meeting_mate_preferred_language'

function readTokenFromStore(store) {
  const token = store.getItem(TOKEN_KEY)
  if (!token) return null

  const rawExpiry = store.getItem(EXPIRES_AT_KEY)
  if (rawExpiry) {
    const expiresAt = Number(rawExpiry)
    if (Number.isFinite(expiresAt) && Date.now() >= expiresAt) {
      store.removeItem(TOKEN_KEY)
      store.removeItem(EXPIRES_AT_KEY)
      store.removeItem(USER_KEY)
      return null
    }
  }
  return token
}

export function getAccessToken() {
  try {
    if (typeof sessionStorage !== 'undefined') {
      const sessionToken = readTokenFromStore(sessionStorage)
      if (sessionToken) return sessionToken
    }
    if (typeof localStorage !== 'undefined') {
      return readTokenFromStore(localStorage)
    }
    return null
  } catch {
    return null
  }
}

export function getStoredUser() {
  try {
    if (typeof sessionStorage !== 'undefined') {
      const sessionRaw = sessionStorage.getItem(USER_KEY)
      if (sessionRaw) return JSON.parse(sessionRaw)
    }
    if (typeof localStorage !== 'undefined') {
      const localRaw = localStorage.getItem(USER_KEY)
      if (localRaw) return JSON.parse(localRaw)
    }
    return null
  } catch {
    return null
  }
}

export function setAuthSession({ accessToken, expiresIn, user, rememberMe = true }) {
  try {
    const target =
      rememberMe || typeof sessionStorage === 'undefined' ? localStorage : sessionStorage
    const other = target === localStorage ? sessionStorage : localStorage

    if (other) {
      other.removeItem(TOKEN_KEY)
      other.removeItem(EXPIRES_AT_KEY)
      other.removeItem(USER_KEY)
    }

    if (accessToken) {
      target.setItem(TOKEN_KEY, accessToken)
    }
    if (typeof expiresIn === 'number' && Number.isFinite(expiresIn) && expiresIn > 0) {
      const expiresAt = Date.now() + expiresIn * 1000
      target.setItem(EXPIRES_AT_KEY, String(expiresAt))
    }
    if (user) {
      target.setItem(USER_KEY, JSON.stringify(user))
    }
  } catch {
    // Ignore storage quota / privacy-mode write errors safely
  }
}

export function updateStoredUser(user) {
  try {
    if (!user) return
    const payload = JSON.stringify(user)
    if (typeof sessionStorage !== 'undefined' && sessionStorage.getItem(TOKEN_KEY)) {
      sessionStorage.setItem(USER_KEY, payload)
      return
    }
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(USER_KEY, payload)
    }
  } catch {
    // Ignore storage errors safely
  }
}

export function clearAuthSession() {
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(EXPIRES_AT_KEY)
      localStorage.removeItem(USER_KEY)
    }
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.removeItem(TOKEN_KEY)
      sessionStorage.removeItem(EXPIRES_AT_KEY)
      sessionStorage.removeItem(USER_KEY)
    }
  } catch {
    // Ignore storage errors safely
  }
}

export function getStoredPreferredLanguage() {
  try {
    const val = localStorage.getItem(LANGUAGE_KEY)
    return typeof val === 'string' && val.trim() ? val.trim().toLowerCase() : null
  } catch {
    return null
  }
}

export function setStoredPreferredLanguage(code) {
  try {
    if (typeof code === 'string' && code.trim()) {
      localStorage.setItem(LANGUAGE_KEY, code.trim().toLowerCase())
    }
  } catch {
    // Ignore storage errors safely
  }
}
