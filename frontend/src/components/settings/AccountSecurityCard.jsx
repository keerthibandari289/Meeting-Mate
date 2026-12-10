import { useState } from 'react'
import { AlertCircle, CheckCircle2, Lock, ShieldCheck } from 'lucide-react'
import { Button } from '../common/Button'
import { Card } from '../common/Card'
import { InputField } from '../common/InputField'
import { StatusBadge } from '../common/StatusBadge'
import { useLanguage } from '../../context/LanguageContext'
import { useAuth } from '../../hooks/useAuth'
import { authService } from '../../services/authService'
import { validatePasswordStrength } from '../../utils/authValidation'
import { parseApiError } from '../../utils/errorUtils'

export function AccountSecurityCard() {
  const { user, isAuthenticated, applySessionFromAuthResponse } = useAuth()
  const { t } = useLanguage()

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [savingPassword, setSavingPassword] = useState(false)
  const [passwordError, setPasswordError] = useState('')
  const [passwordSuccess, setPasswordSuccess] = useState('')

  const handleUpdatePassword = async (event) => {
    event.preventDefault()
    if (!isAuthenticated) {
      setPasswordSuccess('')
      setPasswordError(t('settings.security.loginRequired'))
      return
    }
    setPasswordError('')
    setPasswordSuccess('')

    if (user?.has_password !== false && !currentPassword) {
      setPasswordError(t('auth.login.missingPassword'))
      return
    }
    const pwError = validatePasswordStrength(newPassword)
    if (pwError) {
      setPasswordError(t(pwError))
      return
    }
    if (newPassword !== confirmPassword) {
      setPasswordError(t('auth.register.passwordMismatch'))
      return
    }

    setSavingPassword(true)
    try {
      const authResponse = await authService.setAccountPassword({
        new_password: newPassword,
        confirm_password: confirmPassword,
        current_password: user?.has_password !== false ? currentPassword : null,
      })
      applySessionFromAuthResponse(authResponse)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setPasswordSuccess(t('settings.security.passwordSaved'))
    } catch (err) {
      setPasswordError(parseApiError(err, 'settings.security.passwordError').message)
    } finally {
      setSavingPassword(false)
    }
  }

  return (
    <Card>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-indigo-400/30 bg-indigo-500/15 text-indigo-300">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h3 className="font-display text-base font-semibold text-white">
              {t('settings.security.updatePasswordTitle')}
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              {t('settings.security.updatePasswordSubtitle')}
            </p>
          </div>
        </div>

        <StatusBadge tone={user?.has_password ? 'emerald' : 'amber'}>
          {user?.has_password
            ? t('settings.security.passwordConfiguredBadge')
            : t('settings.security.noPasswordBadge')}
        </StatusBadge>
      </div>

      {passwordError && (
        <div
          role="alert"
          className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-3 text-xs font-medium text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
          <span>{passwordError}</span>
        </div>
      )}

      {passwordSuccess && (
        <div
          role="status"
          className="mb-4 flex items-start gap-2.5 rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-3.5 py-3 text-xs font-medium text-emerald-200"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
          <span>{passwordSuccess}</span>
        </div>
      )}

      <form onSubmit={handleUpdatePassword} noValidate className="space-y-4">
        {user?.has_password !== false && (
          <InputField
            id="settings-current-password"
            label={t('settings.security.currentPasswordLabel')}
            type="password"
            autoComplete="current-password"
            placeholder={t('auth.login.passwordPlaceholder')}
            icon={Lock}
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <InputField
            id="settings-new-password"
            label={t('settings.security.newPasswordLabel')}
            type="password"
            autoComplete="new-password"
            placeholder={t('settings.security.newPasswordPlaceholder')}
            hint={t('auth.register.passwordHint')}
            icon={Lock}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />

          <InputField
            id="settings-confirm-password"
            label={t('settings.security.confirmNewPasswordLabel')}
            type="password"
            autoComplete="new-password"
            placeholder={t('settings.security.confirmNewPasswordPlaceholder')}
            icon={Lock}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
          />
        </div>

        <div className="flex justify-end">
          <Button type="submit" variant="secondary" loading={savingPassword}>
            {t('settings.security.updatePasswordButton')}
          </Button>
        </div>
      </form>
    </Card>
  )
}
