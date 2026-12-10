const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const MOBILE_STRIP_RE = /[\s\-().]+/g
const MOBILE_RE = /^\+?\d{10,15}$/

export function isValidEmail(value) {
  if (typeof value !== 'string') return false
  const trimmed = value.trim()
  return Boolean(trimmed) && EMAIL_RE.test(trimmed)
}

export function normalizeMobileNumber(value) {
  if (typeof value !== 'string') return ''
  return value.trim().replace(MOBILE_STRIP_RE, '')
}

export function isValidMobileNumber(value) {
  const cleaned = normalizeMobileNumber(value)
  return Boolean(cleaned) && MOBILE_RE.test(cleaned)
}

export function validatePasswordStrength(password) {
  if (typeof password !== 'string' || password.length < 8) {
    return 'auth.register.passwordMin'
  }
  if (new TextEncoder().encode(password).length > 72) {
    return 'auth.register.passwordMaxBytes'
  }
  return ''
}
