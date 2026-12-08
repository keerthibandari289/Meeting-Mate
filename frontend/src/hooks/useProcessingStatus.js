import { useCallback, useEffect, useRef, useState } from 'react'
import { meetingService } from '../services/meetingService'
import { parseApiError } from '../utils/errorUtils'

const TERMINAL_STATUSES = new Set(['completed', 'failed'])

export function isTerminalProcessingState(statusData) {
  if (!statusData) return false
  return (
    TERMINAL_STATUSES.has(statusData.status) ||
    TERMINAL_STATUSES.has(statusData.meeting_status)
  )
}

export function useProcessingStatus({
  meetingId,
  initialStatus = null,
  enabled = true,
  intervalMs = 2500,
  onComplete,
  onFailure,
}) {
  const [statusData, setStatusData] = useState(initialStatus)
  const [polling, setPolling] = useState(false)
  const [error, setError] = useState('')

  const inFlightRef = useRef(false)
  const haltedRef = useRef(false)
  const timerRef = useRef(null)
  const onCompleteRef = useRef(onComplete)
  const onFailureRef = useRef(onFailure)
  const notifiedTerminalRef = useRef(null)

  onCompleteRef.current = onComplete
  onFailureRef.current = onFailure

  useEffect(() => {
    setStatusData(initialStatus)
    setError('')
    haltedRef.current = false
    notifiedTerminalRef.current = null
  }, [meetingId, initialStatus])

  const clearScheduledPoll = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current)
      timerRef.current = null
    }
  }, [])

  const fetchOnce = useCallback(async () => {
    if (!meetingId || inFlightRef.current) return null
    inFlightRef.current = true
    setError('')
    try {
      const latest = await meetingService.getMeetingStatus(meetingId)
      setStatusData(latest)

      if (isTerminalProcessingState(latest)) {
        haltedRef.current = true
        setPolling(false)
        const outcome = latest.meeting_status || latest.status
        if (notifiedTerminalRef.current !== outcome) {
          notifiedTerminalRef.current = outcome
          if (outcome === 'completed') {
            onCompleteRef.current?.(latest)
          } else if (outcome === 'failed') {
            onFailureRef.current?.(latest)
          }
        }
      }
      return latest
    } catch (err) {
      const parsed = parseApiError(err, 'meetingDetails.pipeline.statusCheckError')
      setError(parsed.message)
      if (parsed.isUnauthorized || parsed.isForbidden || parsed.status === 404) {
        haltedRef.current = true
        setPolling(false)
      }
      return null
    } finally {
      inFlightRef.current = false
    }
  }, [meetingId])

  useEffect(() => {
    if (!enabled || !meetingId || haltedRef.current || isTerminalProcessingState(statusData)) {
      setPolling(false)
      clearScheduledPoll()
      return undefined
    }

    let cancelled = false
    setPolling(true)

    const scheduleNext = () => {
      clearScheduledPoll()
      if (cancelled || haltedRef.current) return
      timerRef.current = window.setTimeout(async () => {
        if (cancelled || haltedRef.current) return
        const latest = await fetchOnce()
        if (cancelled || haltedRef.current) return
        if (latest && isTerminalProcessingState(latest)) {
          return
        }
        scheduleNext()
      }, intervalMs)
    }

    scheduleNext()

    return () => {
      cancelled = true
      clearScheduledPoll()
    }
  }, [enabled, meetingId, statusData, intervalMs, fetchOnce, clearScheduledPoll])

  const retryPolling = useCallback(async () => {
    haltedRef.current = false
    clearScheduledPoll()
    setPolling(true)
    return fetchOnce()
  }, [clearScheduledPoll, fetchOnce])

  return {
    statusData,
    polling,
    error,
    isTerminal: isTerminalProcessingState(statusData),
    refreshStatus: fetchOnce,
    retryPolling,
  }
}
