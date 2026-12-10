import assert from 'node:assert/strict'
import test from 'node:test'

import en from '../src/i18n/locales/en.js'
import {
  isValidEmail,
  isValidMobileNumber,
  normalizeMobileNumber,
  validatePasswordStrength,
} from '../src/utils/authValidation.js'
import {
  clearAuthSession,
  getAccessToken,
  getStoredUser,
  setAuthSession,
} from '../src/utils/tokenStorage.js'

test('isValidEmail and isValidMobileNumber validate formats cleanly', () => {
  assert.equal(isValidEmail('keerthi@company.com'), true)
  assert.equal(isValidEmail('bad-email'), false)
  assert.equal(isValidEmail(''), false)

  assert.equal(normalizeMobileNumber(' +91 98765-43210 '), '+919876543210')
  assert.equal(isValidMobileNumber('+91 98765-43210'), true)
  assert.equal(isValidMobileNumber('9876543210'), true)
  assert.equal(isValidMobileNumber('12345'), false)
  assert.equal(isValidMobileNumber('abc'), false)
})

test('validatePasswordStrength enforces 8 chars min and 72 bytes max', () => {
  assert.equal(validatePasswordStrength('short'), 'auth.register.passwordMin')
  assert.equal(validatePasswordStrength('StrongPassword123!'), '')
  assert.equal(validatePasswordStrength('a'.repeat(73)), 'auth.register.passwordMaxBytes')
})

test('tokenStorage supports Remember Me persistence vs sessionStorage and clears cleanly', () => {
  function createMemoryStorage() {
    const store = new Map()
    return {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: (k) => store.delete(k),
    }
  }

  globalThis.localStorage = createMemoryStorage()
  globalThis.sessionStorage = createMemoryStorage()

  setAuthSession({
    accessToken: 'jwt-remember',
    expiresIn: 3600,
    user: { id: 1, email: 'u@example.com' },
    rememberMe: true,
  })
  assert.equal(getAccessToken(), 'jwt-remember')
  assert.equal(globalThis.localStorage.getItem('meeting_mate_access_token'), 'jwt-remember')
  assert.equal(globalThis.sessionStorage.getItem('meeting_mate_access_token'), null)

  setAuthSession({
    accessToken: 'jwt-session-only',
    expiresIn: 3600,
    user: { id: 1, email: 'u@example.com' },
    rememberMe: false,
  })
  assert.equal(getAccessToken(), 'jwt-session-only')
  assert.equal(getStoredUser().email, 'u@example.com')
  assert.equal(globalThis.sessionStorage.getItem('meeting_mate_access_token'), 'jwt-session-only')
  assert.equal(globalThis.localStorage.getItem('meeting_mate_access_token'), null)

  clearAuthSession()
  assert.equal(getAccessToken(), null)
  assert.equal(getStoredUser(), null)
})

test('English locale dictionary has email reset keys and zero phone/OTP/passkey keys', () => {
  assert.equal('passkey' in en.auth, false)
  assert.equal('passkeys' in en.settings, false)
  assert.equal('otp' in en.auth, false)
  assert.equal('mobileLabel' in en.auth.register, false)
  assert.equal('mobileSectionTitle' in en.settings.security, false)
  assert.ok(en.auth.login.rememberMe)
  assert.ok(en.auth.login.forgotPasswordLink)
  assert.ok(en.auth.forgotPassword.title)
  assert.ok(en.auth.forgotPassword.sendLinkSubmit)
  assert.ok(en.auth.forgotPassword.resetTitle)
  assert.ok(en.settings.security.updatePasswordTitle)
})
