import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { useAuth } from '../hooks/useAuth'
import { notificationService } from '../services/notificationService'

const NotificationContext = createContext(null)

export function NotificationProvider({ children }) {
  const { isAuthenticated } = useAuth()
  const [unreadCount, setUnreadCount] = useState(0)
  const [loadingUnreadCount, setLoadingUnreadCount] = useState(false)
  const inFlightRef = useRef(false)
  const lastFetchedAtRef = useRef(0)
  const unreadCountRef = useRef(0)

  const refreshUnreadCount = useCallback(
    async ({ force = false } = {}) => {
      if (!isAuthenticated) {
        unreadCountRef.current = 0
        setUnreadCount(0)
        return 0
      }

      const now = Date.now()
      if (!force && (inFlightRef.current || now - lastFetchedAtRef.current < 2000)) {
        return unreadCountRef.current
      }

      inFlightRef.current = true
      setLoadingUnreadCount(true)
      try {
        const res = await notificationService.getUnreadCount()
        const count = typeof res?.unread_count === 'number' ? res.unread_count : 0
        unreadCountRef.current = count
        setUnreadCount(count)
        lastFetchedAtRef.current = Date.now()
        return count
      } catch {
        return unreadCountRef.current
      } finally {
        inFlightRef.current = false
        setLoadingUnreadCount(false)
      }
    },
    [isAuthenticated]
  )

  const syncUnreadCount = useCallback((nextCount) => {
    if (typeof nextCount === 'number' && nextCount >= 0) {
      unreadCountRef.current = nextCount
      setUnreadCount(nextCount)
      lastFetchedAtRef.current = Date.now()
    }
  }, [])

  useEffect(() => {
    if (!isAuthenticated) {
      setUnreadCount(0)
      lastFetchedAtRef.current = 0
      return
    }
    refreshUnreadCount({ force: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAuthenticated])

  useEffect(() => {
    if (!isAuthenticated) return undefined

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        const elapsed = Date.now() - lastFetchedAtRef.current
        if (elapsed >= 30000) {
          refreshUnreadCount({ force: true })
        }
      }
    }

    document.addEventListener('visibilitychange', handleVisibilityChange)
    return () => document.removeEventListener('visibilitychange', handleVisibilityChange)
  }, [isAuthenticated, refreshUnreadCount])

  const value = useMemo(
    () => ({
      unreadCount,
      loadingUnreadCount,
      refreshUnreadCount,
      syncUnreadCount,
    }),
    [unreadCount, loadingUnreadCount, refreshUnreadCount, syncUnreadCount]
  )

  return <NotificationContext.Provider value={value}>{children}</NotificationContext.Provider>
}

export function useNotifications() {
  const ctx = useContext(NotificationContext)
  if (!ctx) {
    throw new Error('useNotifications must be used inside a NotificationProvider')
  }
  return ctx
}
