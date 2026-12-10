import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowRight, CheckCircle2, Lock, Mail } from 'lucide-react'
import { Button } from '../components/common/Button'
import { InputField } from '../components/common/InputField'
import { AuthLayout } from '../components/layout/AuthLayout'
import { useAuth } from '../hooks/useAuth'
import { useTranslation } from '../hooks/useTranslation'
import { isValidEmail } from '../utils/authValidation'
import { parseApiError } from '../utils/errorUtils'

export default function Login() {
  const { login, sessionNotice, clearNotice } = useAuth()
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const fromLocation = location.state?.from
  const redirectTarget =
    fromLocation?.pathname && fromLocation.pathname !== '/login'
      ? `${fromLocation.pathname}${fromLocation.search || ''}`
      : '/dashboard'
  const statusBannerKey =
    location.state?.statusMessage ||
    location.state?.resetMessage ||
    location.state?.verifiedMessage ||
    ''

  const [email, setEmail] = useState(() => location.state?.prefillEmail || '')
  const [password, setPassword] = useState('')
  const [rememberMe, setRememberMe] = useState(true)
  const [fieldErrors, setFieldErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    return () => {
      clearNotice()
    }
  }, [clearNotice])

  const validate = () => {
    const errors = {}
    if (!isValidEmail(email)) {
      errors.email = 'auth.login.invalidEmail'
    }
    if (!password) {
      errors.password = 'auth.login.missingPassword'
    }
    setFieldErrors(errors)
    return Object.keys(errors).length === 0
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setFormError('')
    clearNotice()

    if (!validate()) return

    setSubmitting(true)
    try {
      await login({
        email: email.trim(),
        password,
        rememberMe,
      })
      navigate(redirectTarget, { replace: true })
    } catch (error) {
      const parsed = parseApiError(error, 'auth.login.errorFallback')
      setFormError(parsed.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={t('auth.login.title')}
      subtitle={t('auth.login.subtitle')}
    >
      {statusBannerKey && (
        <div
          role="status"
          className="mb-4 flex items-start gap-2.5 rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-3.5 py-3 text-xs font-medium text-emerald-200"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
          <span>{t(statusBannerKey, { defaultValue: statusBannerKey })}</span>
        </div>
      )}

      {sessionNotice && (
        <div
          role="status"
          className="mb-4 flex items-start gap-2.5 rounded-xl border border-cyan-400/35 bg-cyan-500/12 px-3.5 py-3 text-xs font-medium text-cyan-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" aria-hidden="true" />
          <span>{t(sessionNotice, { defaultValue: sessionNotice })}</span>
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
          id="login-email"
          label={t('auth.login.emailLabel')}
          type="email"
          autoComplete="email"
          placeholder={t('auth.login.emailPlaceholder')}
          icon={Mail}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldErrors.email ? t(fieldErrors.email) : ''}
          required
        />

        <InputField
          id="login-password"
          label={t('auth.login.passwordLabel')}
          type="password"
          autoComplete="current-password"
          placeholder={t('auth.login.passwordPlaceholder')}
          icon={Lock}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={fieldErrors.password ? t(fieldErrors.password) : ''}
          required
        />

        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
          <label
            htmlFor="login-remember-me"
            className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-300 select-none"
          >
            <input
              id="login-remember-me"
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              className="h-4 w-4 rounded border-white/25 bg-[#090F24] text-cyan-400 focus:ring-2 focus:ring-cyan-400/40"
            />
            <span>{t('auth.login.rememberMe')}</span>
          </label>

          <Link
            to="/update-password"
            className="text-xs font-semibold text-cyan-300 transition-colors hover:text-cyan-200 hover:underline"
          >
            {t('settings.security.updatePasswordButton', { defaultValue: 'Update Password' })}
          </Link>
        </div>

        <Button
          type="submit"
          loading={submitting}
          disabled={submitting}
          size="lg"
          className="mt-1 w-full"
        >
          <span>{t('auth.login.submit')}</span>
          {!submitting && <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />}
        </Button>
      </form>

      <div className="mt-6 border-t border-white/[0.08] pt-5 text-center text-sm text-slate-400">
        {t('auth.login.newToApp')}{' '}
        <Link
          to="/register"
          className="font-semibold text-cyan-300 transition-colors hover:text-cyan-200 hover:underline"
        >
          {t('auth.login.createAccountLink')}
        </Link>
      </div>
    </AuthLayout>
  )
}
