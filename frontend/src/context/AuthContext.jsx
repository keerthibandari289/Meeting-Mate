import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { registerAuthCallbacks } from '../services/api'
import { authService } from '../services/authService'
import { parseApiError } from '../utils/errorUtils'
import {
  clearAuthSession,
  getAccessToken,
  getStoredUser,
  setAuthSession,
  updateStoredUser,
} from '../utils/tokenStorage'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getStoredUser())
  const [token, setToken] = useState(() => getAccessToken())
  const [isInitializing, setIsInitializing] = useState(() => Boolean(getAccessToken()))
  const [sessionNotice, setSessionNotice] = useState(null)

  const logout = useCallback((notice = null) => {
    clearAuthSession()
    setToken(null)
    setUser(null)
    setSessionNotice(notice)
  }, [])

  // Subscribe to Axios 401 interceptor (403 permission errors are handled locally per page)
  useEffect(() => {
    registerAuthCallbacks({
      onUnauthorized: () => {
        setToken(null)
        setUser(null)
        setSessionNotice('auth.notices.sessionExpired')
      },
    })

    return () => {
      registerAuthCallbacks({})
    }
  }, [])

  // Validate stored token on app mount via GET /auth/me
  useEffect(() => {
    let active = true

    async function verifySession() {
      const existingToken = getAccessToken()
      if (!existingToken) {
        if (active) {
          setToken(null)
          setUser(null)
          setIsInitializing(false)
        }
        return
      }

      try {
        const currentUser = await authService.getCurrentUser()
        if (!active) return
        setUser(currentUser)
        updateStoredUser(currentUser)
      } catch (error) {
        if (!active) return
        const parsed = parseApiError(error)
        if (parsed.isUnauthorized) {
          clearAuthSession()
          setToken(null)
          setUser(null)
        }
      } finally {
        if (active) {
          setIsInitializing(false)
        }
      }
    }

    verifySession()
    return () => {
      active = false
    }
  }, [])

  const applySessionFromAuthResponse = useCallback((response, { rememberMe = true } = {}) => {
    setAuthSession({
      accessToken: response.access_token,
      expiresIn: response.expires_in,
      user: response.user,
      rememberMe,
    })
    setToken(response.access_token)
    setUser(response.user)
    return response
  }, [])

  const login = useCallback(
    async ({ email, password, rememberMe = false }) => {
      setSessionNotice(null)
      const response = await authService.login({
        email,
        password,
        remember_me: Boolean(rememberMe),
      })
      applySessionFromAuthResponse(response, { rememberMe: Boolean(rememberMe) })
      return response.user
    },
    [applySessionFromAuthResponse]
  )

  const register = useCallback(
    async (payload) => {
      setSessionNotice(null)
      const response = await authService.register(payload)
      if (response?.access_token && response?.user) {
        applySessionFromAuthResponse(response, { rememberMe: true })
      }
      return response
    },
    [applySessionFromAuthResponse]
  )

  const syncUser = useCallback((nextUser) => {
    if (!nextUser) return
    setUser(nextUser)
    updateStoredUser(nextUser)
  }, [])

  const clearNotice = useCallback(() => {
    setSessionNotice(null)
  }, [])

  const value = useMemo(
    () => ({
      user,
      token,
      isAuthenticated: Boolean(token && user),
      isInitializing,
      sessionNotice,
      login,
      register,
      applySessionFromAuthResponse,
      syncUser,
      logout,
      clearNotice,
    }),
    [
      user,
      token,
      isInitializing,
      sessionNotice,
      login,
      register,
      applySessionFromAuthResponse,
      syncUser,
      logout,
      clearNotice,
    ]
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuthContext() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuthContext must be used within an AuthProvider')
  }
  return ctx
}
