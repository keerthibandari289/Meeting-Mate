import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ArrowLeft, ArrowRight, CheckCircle2, Mail } from 'lucide-react'
import { Button } from '../components/common/Button'
import { InputField } from '../components/common/InputField'
import { AuthLayout } from '../components/layout/AuthLayout'
import { useTranslation } from '../hooks/useTranslation'
import { authService } from '../services/authService'
import { isValidEmail } from '../utils/authValidation'
import { parseApiError } from '../utils/errorUtils'

export default function ForgotPassword() {
  const { t } = useTranslation()

  const [email, setEmail] = useState('')
  const [fieldError, setFieldError] = useState('')
  const [formError, setFormError] = useState('')
  const [sentNotice, setSentNotice] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (event) => {
    event.preventDefault()
    setFieldError('')
    setFormError('')

    if (!isValidEmail(email)) {
      setFieldError('auth.login.invalidEmail')
      return
    }

    setSubmitting(true)
    try {
      await authService.forgotPassword({ email: email.trim() })
      setSentNotice(true)
    } catch (error) {
      const parsed = parseApiError(error, 'auth.forgotPassword.requestErrorFallback')
      setFormError(parsed.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      title={t('auth.forgotPassword.title')}
      subtitle={t('auth.forgotPassword.subtitle')}
    >
      {sentNotice && (
        <div
          role="status"
          className="mb-4 space-y-1 rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-3.5 py-3 text-xs font-medium text-emerald-200"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
            <span>{t('auth.forgotPassword.genericSentNotice')}</span>
          </div>
          <p className="ps-6 text-emerald-200/80">{t('auth.forgotPassword.expiryHint')}</p>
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
          onChange={(e) => setEmail(e.target.value)}
          error={fieldError ? t(fieldError) : ''}
          required
        />

        <Button
          type="submit"
          loading={submitting}
          disabled={submitting}
          size="lg"
          className="w-full"
        >
          <span>{t('auth.forgotPassword.sendLinkSubmit')}</span>
          {!submitting && <ArrowRight className="h-4 w-4 rtl:rotate-180" aria-hidden="true" />}
        </Button>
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
