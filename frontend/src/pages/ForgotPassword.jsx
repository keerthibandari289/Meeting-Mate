import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ArrowLeft, ArrowRight, CheckCircle2, Clock, Mail } from 'lucide-react'
import { Button } from '../components/common/Button'
import { InputField } from '../components/common/InputField'
import { AuthLayout } from '../components/layout/AuthLayout'
import { useTranslation } from '../hooks/useTranslation'
import { formatLocalizedNumber } from '../i18n/formatters'
import { authService } from '../services/authService'
import { isValidEmail } from '../utils/authValidation'
import { parseApiError } from '../utils/errorUtils'

export const DEFAULT_RESET_COOLDOWN_SECONDS = 60
const COOLDOWN_STORAGE_KEY = 'mm_forgot_password_cooldown'

function normalizeEmail(raw) {
  return String(raw || '').trim().toLowerCase()
}

function readStoredCooldown(targetEmail = '') {
  try {
    const storage = globalThis?.sessionStorage
    if (!storage) return null
    const raw = storage.getItem(COOLDOWN_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed.cooldownUntilMs !== 'number') return null
    if (parsed.cooldownUntilMs <= Date.now()) {
      return { email: parsed.email || '', remaining: 0, expired: true }
    }
    if (targetEmail && normalizeEmail(parsed.email) !== normalizeEmail(targetEmail)) {
      return null
    }
    return {
      email: parsed.email || '',
      cooldownUntilMs: parsed.cooldownUntilMs,
      remaining: Math.max(1, Math.ceil((parsed.cooldownUntilMs - Date.now()) / 1000)),
      expired: false,
    }
  } catch {
    return null
  }
}

function saveStoredCooldown(email, cooldownUntilMs) {
  try {
    const storage = globalThis?.sessionStorage
    if (!storage) return
    storage.setItem(
      COOLDOWN_STORAGE_KEY,
      JSON.stringify({ email: normalizeEmail(email), cooldownUntilMs }),
    )
  } catch {
    // Ignore storage unavailability cleanly
  }
}

function extractRetryAfterSeconds(error) {
  const fromBody = Number(error?.response?.data?.retry_after_seconds)
  if (Number.isFinite(fromBody) && fromBody > 0) return Math.ceil(fromBody)

  const headerVal =
    error?.response?.headers?.['retry-after'] ??
    error?.response?.headers?.['Retry-After']
  const fromHeader = Number(headerVal)
  if (Number.isFinite(fromHeader) && fromHeader > 0) return Math.ceil(fromHeader)

  return null
}

export default function ForgotPassword() {
  const { t, uiLanguage } = useTranslation()

  const initialCooldown = readStoredCooldown()
  const [email, setEmail] = useState(initialCooldown?.email || '')
  const [lastRequestedEmail, setLastRequestedEmail] = useState(initialCooldown?.email || '')
  const [fieldError, setFieldError] = useState('')
  const [formError, setFormError] = useState('')
  const [sentNotice, setSentNotice] = useState(Boolean(initialCooldown && !initialCooldown.expired))
  const [hasRequested, setHasRequested] = useState(Boolean(initialCooldown))
  const [cooldownUntilMs, setCooldownUntilMs] = useState(initialCooldown?.cooldownUntilMs || 0)
  const [cooldownSeconds, setCooldownSeconds] = useState(initialCooldown?.remaining || 0)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!cooldownUntilMs) {
      setCooldownSeconds(0)
      return undefined
    }

    const computeRemaining = () => {
      const rem = Math.max(0, Math.ceil((cooldownUntilMs - Date.now()) / 1000))
      setCooldownSeconds(rem)
      if (rem <= 0) {
        setCooldownUntilMs(0)
      }
      return rem
    }

    if (computeRemaining() <= 0) return undefined

    const intervalId = setInterval(() => {
      if (computeRemaining() <= 0) {
        clearInterval(intervalId)
      }
    }, 1000)

    return () => clearInterval(intervalId)
  }, [cooldownUntilMs])

  const startCooldown = (targetEmail, seconds) => {
    const normalized = normalizeEmail(targetEmail)
    const safeSeconds = Math.max(1, Math.round(Number(seconds) || DEFAULT_RESET_COOLDOWN_SECONDS))
    const untilMs = Date.now() + safeSeconds * 1000
    setLastRequestedEmail(normalized)
    setHasRequested(true)
    setCooldownUntilMs(untilMs)
    setCooldownSeconds(safeSeconds)
    saveStoredCooldown(normalized, untilMs)
  }

  const handleEmailChange = (e) => {
    const nextEmail = e.target.value
    setEmail(nextEmail)
    const normalizedNext = normalizeEmail(nextEmail)
    const storedForNext = normalizedNext ? readStoredCooldown(normalizedNext) : null
    if (storedForNext && !storedForNext.expired) {
      setCooldownUntilMs(storedForNext.cooldownUntilMs)
      setCooldownSeconds(storedForNext.remaining)
      setLastRequestedEmail(normalizedNext)
      setHasRequested(true)
    } else if (normalizedNext !== lastRequestedEmail) {
      setCooldownUntilMs(0)
      setCooldownSeconds(0)
      setHasRequested(false)
    }
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (submitting || cooldownSeconds > 0) return

    setFieldError('')
    setFormError('')

    if (!isValidEmail(email)) {
      setFieldError('auth.login.invalidEmail')
      return
    }

    const trimmedEmail = email.trim()
    setSubmitting(true)
    try {
      const data = await authService.forgotPassword({ email: trimmedEmail })
      setSentNotice(true)
      const serverCooldown =
        Number(data?.retry_after_seconds || data?.cooldown_seconds) ||
        DEFAULT_RESET_COOLDOWN_SECONDS
      startCooldown(trimmedEmail, serverCooldown)
    } catch (error) {
      const status = error?.response?.status
      const retryAfter = status === 429 ? extractRetryAfterSeconds(error) : null
      if (retryAfter) {
        startCooldown(trimmedEmail, retryAfter)
        setSentNotice(true)
        setFormError('')
      } else {
        const parsed = parseApiError(error, 'auth.forgotPassword.requestErrorFallback')
        setFormError(parsed.message)
      }
    } finally {
      setSubmitting(false)
    }
  }

  const formattedSeconds = formatLocalizedNumber(cooldownSeconds, uiLanguage)
  const isCoolingDown = cooldownSeconds > 0
  const buttonLabel = isCoolingDown
    ? t('auth.forgotPassword.resendLinkIn', { seconds: formattedSeconds })
    : hasRequested
      ? t('auth.forgotPassword.resendLinkSubmit')
      : t('auth.forgotPassword.sendLinkSubmit')

  return (
    <AuthLayout
      title={t('auth.forgotPassword.title')}
      subtitle={t('auth.forgotPassword.subtitle')}
    >
      {sentNotice && (
        <div
          role="status"
          className="mb-4 space-y-1.5 rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-3.5 py-3 text-xs font-medium text-emerald-200"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
            <span>{t('auth.forgotPassword.genericSentNotice')}</span>
          </div>
          <p className="ps-6 text-emerald-200/80">{t('auth.forgotPassword.expiryHint')}</p>
          {isCoolingDown && (
            <p
              data-testid="forgot-cooldown-timer"
              className="flex items-center gap-1.5 ps-6 pt-0.5 font-semibold text-cyan-200"
            >
              <Clock className="h-3.5 w-3.5 shrink-0 text-cyan-300" aria-hidden="true" />
              <span>{t('auth.forgotPassword.resendAvailableIn', { seconds: formattedSeconds })}</span>
            </p>
          )}
        </div>
      )}

      {formError && (
        <div
          role="alert"
          className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
          <span>{formError}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <InputField
          id="forgot-email"
          label={t('auth.forgotPassword.emailLabel')}
          type="email"
          autoComplete="email"
          placeholder={t('auth.forgotPassword.emailPlaceholder')}
          icon={Mail}
          value={email}
          onChange={handleEmailChange}
          error={fieldError ? t(fieldError) : ''}
          required
        />

        <Button
          type="submit"
          loading={submitting}
          disabled={submitting || isCoolingDown}
          size="lg"
          className="w-full"
        >
          <span>{buttonLabel}</span>
          {!submitting && !isCoolingDown && (
            <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
          )}
        </Button>

        {isCoolingDown && !sentNotice && (
          <p
            data-testid="forgot-cooldown-timer"
            className="flex items-center justify-center gap-1.5 text-xs font-medium text-cyan-200"
          >
            <Clock className="h-3.5 w-3.5 shrink-0 text-cyan-300" aria-hidden="true" />
            <span>{t('auth.forgotPassword.resendAvailableIn', { seconds: formattedSeconds })}</span>
          </p>
        )}
      </form>

      <div className="mt-6 border-t border-white/[0.08] pt-5 text-center text-sm text-slate-400">
        <Link
          to="/login"
          className="inline-flex items-center gap-1.5 font-semibold text-cyan-300 transition-colors hover:text-cyan-200 hover:underline"
        >
          <ArrowLeft className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
          <span>{t('auth.forgotPassword.backToSignIn')}</span>
        </Link>
      </div>
    </AuthLayout>
  )
}
