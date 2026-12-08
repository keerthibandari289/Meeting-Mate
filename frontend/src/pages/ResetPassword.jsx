import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle, ArrowLeft, ArrowRight, Loader2, Lock } from 'lucide-react'
import { Button } from '../components/common/Button'
import { InputField } from '../components/common/InputField'
import { AuthLayout } from '../components/layout/AuthLayout'
import { useTranslation } from '../hooks/useTranslation'
import { authService } from '../services/authService'
import { validatePasswordStrength } from '../utils/authValidation'
import { parseApiError } from '../utils/errorUtils'

export default function ResetPassword() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const token = (searchParams.get('token') || '').trim()

  const [tokenStatus, setTokenStatus] = useState(() => (token ? 'validating' : 'invalid'))
  const [tokenError, setTokenError] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    let active = true

    async function checkToken() {
      if (!token) {
        setTokenStatus('invalid')
        setTokenError(t('auth.forgotPassword.invalidOrExpiredToken'))
        return
      }

      setTokenStatus('validating')
      setTokenError('')
      try {
        await authService.validateResetToken({ token })
        if (active) {
          setTokenStatus('valid')
        }
      } catch (error) {
        if (active) {
          setTokenStatus('invalid')
          setTokenError(parseApiError(error, 'auth.forgotPassword.invalidOrExpiredToken').message)
        }
      }
    }

    checkToken()
    return () => {
      active = false
    }
  }, [token, t])

  const validateFields = () => {
    const errors = {}
    const pwError = validatePasswordStrength(newPassword)
    if (pwError) {
      errors.newPassword = pwError
    }
    if (confirmPassword !== newPassword) {
      errors.confirmPassword = 'auth.register.passwordMismatch'
    }
    setFieldErrors(errors)
    return Object.keys(errors).length === 0
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setFormError('')
    if (!validateFields()) return

    setSubmitting(true)
    try {
      await authService.resetPassword({
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      })
      navigate('/login', {
        replace: true,
        state: {
          resetMessage: 'auth.forgotPassword.resetSuccess',
        },
      })
    } catch (error) {
      const parsed = parseApiError(error, 'auth.forgotPassword.resetErrorFallback')
      setFormError(parsed.message)
      if (parsed.status === 400) {
        setTokenStatus('invalid')
        setTokenError(parsed.message)
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={t('auth.forgotPassword.resetTitle')}
      subtitle={t('auth.forgotPassword.resetSubtitle')}
    >
      {tokenStatus === 'validating' ? (
        <div className="flex flex-col items-center justify-center gap-3 py-8 text-center">
          <Loader2 className="h-6 w-6 animate-spin text-cyan-400" aria-hidden="true" />
          <p className="text-sm text-slate-300">{t('auth.forgotPassword.validatingLink')}</p>
        </div>
      ) : tokenStatus === 'invalid' ? (
        <div className="space-y-4">
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
            <span>{tokenError || t('auth.forgotPassword.invalidOrExpiredToken')}</span>
          </div>

          <Link
            to="/forgot-password"
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-cyan-400/35 bg-cyan-500/15 px-4 py-2.5 text-sm font-semibold text-cyan-200 transition-colors hover:bg-cyan-500/25"
          >
            <span>{t('auth.forgotPassword.requestNewLink')}</span>
            <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          {formError && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
              <span>{formError}</span>
            </div>
          )}

          <InputField
            id="reset-new-password"
            label={t('settings.security.newPasswordLabel')}
            type="password"
            autoComplete="new-password"
            placeholder={t('settings.security.newPasswordPlaceholder')}
            hint={t('auth.register.passwordHint')}
            icon={Lock}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            error={fieldErrors.newPassword ? t(fieldErrors.newPassword) : ''}
            required
          />

          <InputField
            id="reset-confirm-password"
            label={t('settings.security.confirmNewPasswordLabel')}
            type="password"
            autoComplete="new-password"
            placeholder={t('settings.security.confirmNewPasswordPlaceholder')}
            icon={Lock}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            error={fieldErrors.confirmPassword ? t(fieldErrors.confirmPassword) : ''}
            required
          />

          <Button
            type="submit"
            loading={submitting}
            disabled={submitting}
            size="lg"
            className="mt-2 w-full"
          >
            <span>{t('settings.security.updatePasswordButton')}</span>
            {!submitting && <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />}
          </Button>
        </form>
      )}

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
