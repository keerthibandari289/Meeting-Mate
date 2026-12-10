import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowRight, Globe, Lock, Mail, Phone, User } from 'lucide-react'
import { Button } from '../components/common/Button'
import { InputField } from '../components/common/InputField'
import { AuthLayout } from '../components/layout/AuthLayout'
import { useLanguage } from '../context/LanguageContext'
import { useAuth } from '../hooks/useAuth'
import { isValidEmail, isValidMobileNumber, validatePasswordStrength } from '../utils/authValidation'
import { parseApiError } from '../utils/errorUtils'

function detectBrowserTimezone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

export default function Register() {
  const { register } = useAuth()
  const { languages, uiLanguage, t } = useLanguage()
  const navigate = useNavigate()

  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [mobileNumber, setMobileNumber] = useState('')
  const [preferredLanguage, setPreferredLanguage] = useState(() => uiLanguage || 'en')
  const [timezone] = useState(() => detectBrowserTimezone())
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  const [fieldErrors, setFieldErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const validateFields = () => {
    const errors = {}
    if (!name.trim()) {
      errors.name = 'auth.register.nameRequired'
    }
    if (!isValidEmail(email)) {
      errors.email = 'auth.register.invalidEmail'
    }
    if (mobileNumber.trim() && !isValidMobileNumber(mobileNumber)) {
      errors.mobileNumber = 'Enter a valid mobile number (10 to 15 digits).'
    }
    const pwError = validatePasswordStrength(password)
    if (pwError) {
      errors.password = pwError
    }
    if (confirmPassword !== password) {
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
      await register({
        name: name.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
        preferred_language: preferredLanguage,
        timezone,
        mobile_number: mobileNumber.trim(),
      })
      navigate('/dashboard', { replace: true })
    } catch (error) {
      const parsed = parseApiError(error, 'auth.register.errorFallback')
      setFormError(parsed.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={t('auth.register.title')}
      subtitle={t('auth.register.subtitle')}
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
          id="register-name"
          label={t('auth.register.nameLabel')}
          type="text"
          autoComplete="name"
          placeholder={t('auth.register.namePlaceholder')}
          icon={User}
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={fieldErrors.name ? t(fieldErrors.name) : ''}
          required
        />

        <InputField
          id="register-email"
          label={t('auth.register.emailLabel')}
          type="email"
          autoComplete="email"
          placeholder={t('auth.register.emailPlaceholder')}
          icon={Mail}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldErrors.email ? t(fieldErrors.email) : ''}
          required
        />

        <InputField
          id="register-mobile"
          label={t('auth.register.mobileOptionalLabel', {
            defaultValue: 'Mobile number (optional)',
          })}
          type="tel"
          autoComplete="tel"
          placeholder="+91 98765 43210"
          hint={t('auth.register.mobileOptionalHint', {
            defaultValue: 'Optional mobile number for your profile.',
          })}
          icon={Phone}
          value={mobileNumber}
          onChange={(e) => setMobileNumber(e.target.value)}
          error={fieldErrors.mobileNumber || ''}
        />

        <div className="space-y-1.5">
          <label
            htmlFor="register-language"
            className="block text-xs font-semibold uppercase tracking-wide text-slate-300"
          >
            {t('auth.register.languageLabel')}
          </label>
          <div className="relative">
            <Globe
              className="pointer-events-none absolute start-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-cyan-400"
              aria-hidden="true"
            />
            <select
              id="register-language"
              name="preferred_language"
              value={preferredLanguage}
              onChange={(e) => setPreferredLanguage(e.target.value)}
              className="w-full rounded-xl border border-white/12 bg-[#090F24]/90 py-2.5 ps-10 pe-3.5 text-sm text-slate-100 transition-colors hover:border-white/25 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            >
              {languages.length === 0 ? (
                <option value={preferredLanguage} className="bg-[#0B1228] text-slate-100">
                  {preferredLanguage.toUpperCase()}
                </option>
              ) : (
                languages.map((lang) => (
                  <option key={lang.code} value={lang.code} className="bg-[#0B1228] text-slate-100">
                    {lang.name}
                  </option>
                ))
              )}
            </select>
          </div>
          <p className="text-xs text-slate-400">
            {t('auth.register.timezoneDetected', { timezone })}
          </p>
        </div>

        <InputField
          id="register-password"
          label={t('auth.register.passwordLabel')}
          type="password"
          autoComplete="new-password"
          placeholder={t('auth.register.passwordPlaceholder')}
          hint={t('auth.register.passwordHint')}
          icon={Lock}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={fieldErrors.password ? t(fieldErrors.password) : ''}
          required
        />

        <InputField
          id="register-confirm-password"
          label={t('auth.register.confirmPasswordLabel')}
          type="password"
          autoComplete="new-password"
          placeholder={t('auth.register.confirmPasswordPlaceholder')}
          icon={Lock}
          value={confirmPassword}
          onChange={(e) => setConfirmPassword(e.target.value)}
          error={fieldErrors.confirmPassword ? t(fieldErrors.confirmPassword) : ''}
          required
        />

        <Button type="submit" loading={submitting} size="lg" className="mt-2 w-full">
          <span>{t('auth.register.submit')}</span>
          {!submitting && <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />}
        </Button>
      </form>

      <div className="mt-6 border-t border-white/[0.08] pt-5 text-center text-sm text-slate-400">
        {t('auth.register.alreadyHaveAccount')}{' '}
        <Link
          to="/login"
          className="font-semibold text-cyan-300 transition-colors hover:text-cyan-200 hover:underline"
        >
          {t('auth.register.signInLink')}
        </Link>
      </div>
    </AuthLayout>
  )
}
