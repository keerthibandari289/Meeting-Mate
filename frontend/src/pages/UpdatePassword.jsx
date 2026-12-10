import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, ArrowRight, Lock, Mail } from 'lucide-react'
import { Button } from '../components/common/Button'
import { InputField } from '../components/common/InputField'
import { AuthLayout } from '../components/layout/AuthLayout'
import { useAuth } from '../hooks/useAuth'
import { useTranslation } from '../hooks/useTranslation'
import { authService } from '../services/authService'
import { isValidEmail, validatePasswordStrength } from '../utils/authValidation'
import { parseApiError } from '../utils/errorUtils'

export default function UpdatePassword() {
  const { t } = useTranslation()
  const { isAuthenticated, logout } = useAuth()
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  const [fieldErrors, setFieldErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const validateFields = () => {
    const errors = {}
    if (!isValidEmail(email)) {
      errors.email = 'auth.login.invalidEmail'
    }
    if (!currentPassword) {
      errors.currentPassword = 'auth.login.missingPassword'
    }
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

    const trimmedEmail = email.trim()
    setSubmitting(true)
    try {
      await authService.updatePassword({
        email: trimmedEmail,
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      })

      if (isAuthenticated) {
        logout()
      }

      navigate('/login', {
        replace: true,
        state: {
          statusMessage: 'auth.forgotPassword.resetSuccess',
          prefillEmail: trimmedEmail,
        },
      })
    } catch (error) {
      const parsed = parseApiError(error, 'settings.security.passwordError')
      setFormError(parsed.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={t('settings.security.updatePasswordTitle', { defaultValue: 'Update Password' })}
      subtitle={t('settings.security.updatePasswordWithEmailSubtitle', {
        defaultValue:
          'Verify your registered email and current password to set a new password.',
      })}
    >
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
          id="update-email"
          label={t('auth.login.emailLabel', { defaultValue: 'Registered Email Address' })}
          type="email"
          autoComplete="email"
          placeholder={t('auth.login.emailPlaceholder', { defaultValue: 'you@company.com' })}
          icon={Mail}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldErrors.email ? t(fieldErrors.email) : ''}
          required
        />

        <InputField
          id="update-current-password"
          label={t('settings.security.currentPasswordLabel', { defaultValue: 'Current Password' })}
          type="password"
          autoComplete="current-password"
          placeholder={t('auth.login.passwordPlaceholder', {
            defaultValue: 'Enter your current password',
          })}
          icon={Lock}
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          error={fieldErrors.currentPassword ? t(fieldErrors.currentPassword) : ''}
          required
        />

        <InputField
          id="update-new-password"
          label={t('settings.security.newPasswordLabel', { defaultValue: 'New Password' })}
          type="password"
          autoComplete="new-password"
          placeholder={t('settings.security.newPasswordPlaceholder', {
            defaultValue: 'Minimum 8 characters',
          })}
          hint={t('auth.register.passwordHint')}
          icon={Lock}
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          error={fieldErrors.newPassword ? t(fieldErrors.newPassword) : ''}
          required
        />

        <InputField
          id="update-confirm-password"
          label={t('settings.security.confirmNewPasswordLabel', {
            defaultValue: 'Confirm New Password',
          })}
          type="password"
          autoComplete="new-password"
          placeholder={t('settings.security.confirmNewPasswordPlaceholder', {
            defaultValue: 'Re-enter your new password',
          })}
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
          <span>{t('settings.security.updatePasswordButton', { defaultValue: 'Update Password' })}</span>
          {!submitting && <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />}
        </Button>
      </form>

      <div className="mt-6 border-t border-white/[0.08] pt-5 text-center text-sm text-slate-400">
        <Link
          to="/login"
          className="inline-flex items-center gap-1.5 font-semibold text-cyan-300 transition-colors hover:text-cyan-200 hover:underline"
        >
          <ArrowLeft className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />
          <span>{t('auth.forgotPassword.backToSignIn', { defaultValue: 'Back to sign in' })}</span>
        </Link>
      </div>
    </AuthLayout>
  )
}
