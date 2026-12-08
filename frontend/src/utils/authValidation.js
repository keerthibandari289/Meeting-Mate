const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

export function isValidEmail(value) {
  if (typeof value !== 'string') return false
  const trimmed = value.trim()
  return Boolean(trimmed) && EMAIL_RE.test(trimmed)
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
