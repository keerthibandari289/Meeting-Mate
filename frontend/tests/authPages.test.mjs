import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test, { after, before } from 'node:test'
import { pathToFileURL } from 'node:url'
import { build } from 'esbuild'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'

function createMemoryStorage() {
  const store = new Map()
  return {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  }
}

let tempDir
let bundleMod

before(async () => {
  globalThis.localStorage = createMemoryStorage()
  globalThis.sessionStorage = createMemoryStorage()

  tempDir = fs.mkdtempSync(path.join('D:/meeting/frontend/tests', '.tmp-auth-bundle-'))
  const outfile = path.join(tempDir, 'auth_bundle.mjs')

  await build({
    stdin: {
      contents: `
        export { AuthProvider } from './src/context/AuthContext.jsx'
        export { LanguageProvider } from './src/context/LanguageContext.jsx'
        export { default as api } from './src/services/api.js'
        export { authService } from './src/services/authService.js'
        export { default as Register } from './src/pages/Register.jsx'
        export { default as Login } from './src/pages/Login.jsx'
        export { default as ForgotPassword } from './src/pages/ForgotPassword.jsx'
        export { default as ResetPassword } from './src/pages/ResetPassword.jsx'
        export { AccountSecurityCard } from './src/components/settings/AccountSecurityCard.jsx'
      `,
      resolveDir: 'D:/meeting/frontend',
      sourcefile: 'entry.js',
      loader: 'js',
    },
    bundle: true,
    platform: 'node',
    format: 'esm',
    jsx: 'automatic',
    define: { 'import.meta.env': '{}' },
    loader: { '.svg': 'dataurl' },
    packages: 'external',
    outfile,
  })

  bundleMod = await import(pathToFileURL(outfile).href)
})

after(() => {
  if (tempDir) {
    fs.rmSync(tempDir, { recursive: true, force: true })
  }
})

function renderPage(Component, initialEntry = '/') {
  const { AuthProvider, LanguageProvider } = bundleMod
  return renderToStaticMarkup(
    React.createElement(
      MemoryRouter,
      { initialEntries: [initialEntry] },
      React.createElement(
        AuthProvider,
        null,
        React.createElement(LanguageProvider, null, React.createElement(Component)),
      ),
    ),
  )
}

test('Register page renders Name, Work Email, Preferred Language, Password & Confirm Password with zero phone or OTP fields', () => {
  const html = renderPage(bundleMod.Register, '/register')

  assert.match(html, /id="register-name"/)
  assert.match(html, /id="register-email"/)
  assert.match(html, /id="register-language"/)
  assert.match(html, /id="register-password"/)
  assert.match(html, /id="register-confirm-password"/)
  assert.match(html, /Create account/)

  assert.doesNotMatch(html, /register-mobile/i)
  assert.doesNotMatch(html, /register-otp/i)
  assert.doesNotMatch(html, /type="tel"/)
  assert.doesNotMatch(html, /SMS/i)
})

test('Login page renders Email, Password, Remember Me, Forgot Password link, Create Account link & reset banner', () => {
  const html = renderPage(bundleMod.Login, {
    pathname: '/login',
    state: { resetMessage: 'auth.forgotPassword.resetSuccess' },
  })

  assert.match(html, /id="login-email"/)
  assert.match(html, /id="login-password"/)
  assert.match(html, /id="login-remember-me"/)
  assert.match(html, /href="\/forgot-password"/)
  assert.match(html, /Forgot password\?/)
  assert.match(html, /href="\/register"/)
  assert.match(html, /Password updated successfully\. Sign in with your new password\./)
})

test('ForgotPassword page renders email reset link request form and sign-in return link', () => {
  const html = renderPage(bundleMod.ForgotPassword, '/forgot-password')

  assert.match(html, /Reset your password/)
  assert.match(html, /id="forgot-email"/)
  assert.match(html, /Send reset link/)
  assert.match(html, /href="\/login"/)
  assert.match(html, /Back to sign in/)
})

test('ResetPassword page handles missing/invalid token CTA and token validation state cleanly', () => {
  const missingTokenHtml = renderPage(bundleMod.ResetPassword, '/reset-password')
  assert.match(missingTokenHtml, /This password reset link is invalid or has expired\./)
  assert.match(missingTokenHtml, /href="\/forgot-password"/)
  assert.match(missingTokenHtml, /Request a new reset link/)
  assert.match(missingTokenHtml, /href="\/login"/)

  const validatingHtml = renderPage(bundleMod.ResetPassword, '/reset-password?token=secure-token-123')
  assert.match(validatingHtml, /Validating password reset link\.\.\./)
})

test('ResetPassword source validates token on mount and redirects to /login on success without auto-login', () => {
  const source = fs.readFileSync('D:/meeting/frontend/src/pages/ResetPassword.jsx', 'utf8')
  assert.match(source, /authService\.validateResetToken/)
  assert.match(source, /authService\.resetPassword/)
  assert.match(source, /navigate\('\/login'/)
  assert.match(source, /resetMessage:\s*'auth\.forgotPassword\.resetSuccess'/)
  assert.doesNotMatch(source, /applySessionFromAuthResponse/)
})

test('AccountSecurityCard preserves Update Password UI and removes mobile OTP controls', () => {
  const html = renderPage(bundleMod.AccountSecurityCard, '/settings')

  assert.match(html, /Update Password/)
  assert.match(html, /id="settings-new-password"/)
  assert.match(html, /id="settings-confirm-password"/)
  assert.match(html, /Update password/)

  assert.doesNotMatch(html, /settings-mobile/i)
  assert.doesNotMatch(html, /Send SMS Code/i)
})

test('AppRoutes exposes /forgot-password & /reset-password and omits /verify-otp', () => {
  const routesSource = fs.readFileSync('D:/meeting/frontend/src/routes/AppRoutes.jsx', 'utf8')
  assert.match(routesSource, /path="\/forgot-password"/)
  assert.match(routesSource, /path="\/reset-password"/)
  assert.doesNotMatch(routesSource, /\/verify-otp/)
})

test('authService sends email-only registration and reset-link payloads with zero mobile OTP methods', async () => {
  const { api, authService } = bundleMod
  const calls = []
  const originalAdapter = api.defaults.adapter
  api.defaults.adapter = async (config) => {
    calls.push({
      method: config.method?.toUpperCase(),
      url: config.url,
      params: config.params,
      data: config.data ? JSON.parse(config.data) : null,
    })
    return {
      data: { ok: true },
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    }
  }

  try {
    assert.equal('verifyRegistrationOtp' in authService, false)
    assert.equal('resendRegistrationOtp' in authService, false)
    assert.equal('sendAccountMobileOtp' in authService, false)
    assert.equal('verifyAccountMobileOtp' in authService, false)

    await authService.register({
      name: 'Keerthi',
      email: 'keerthi@example.com',
      password: 'StrongPassword123!',
      confirm_password: 'StrongPassword123!',
      preferred_language: 'te',
      timezone: 'Asia/Kolkata',
    })
    await authService.forgotPassword({ email: 'keerthi@example.com' })
    await authService.validateResetToken({ token: 'tok-abc' })
    await authService.resetPassword({
      token: 'tok-abc',
      new_password: 'NewPassword456!',
      confirm_password: 'NewPassword456!',
    })
    await authService.setAccountPassword({
      current_password: 'NewPassword456!',
      new_password: 'UpdatedPassword789!',
      confirm_password: 'UpdatedPassword789!',
    })

    assert.equal(calls.length, 5)
    assert.equal(calls[0].url, '/auth/register')
    assert.equal('mobile_number' in calls[0].data, false)
    assert.deepEqual(calls[1], {
      method: 'POST',
      url: '/auth/forgot-password',
      params: undefined,
      data: { email: 'keerthi@example.com' },
    })
    assert.deepEqual(calls[2], {
      method: 'GET',
      url: '/auth/reset-password/validate',
      params: { token: 'tok-abc' },
      data: null,
    })
    assert.deepEqual(calls[3], {
      method: 'POST',
      url: '/auth/reset-password',
      params: undefined,
      data: {
        token: 'tok-abc',
        new_password: 'NewPassword456!',
        confirm_password: 'NewPassword456!',
      },
    })
    assert.equal(calls[4].url, '/auth/password/set')
  } finally {
    api.defaults.adapter = originalAdapter
  }
})

test('ForgotPassword enforces resend cooldown countdown, disabled button state, and Resend reset link transition', () => {
  const forgotSrc = fs.readFileSync('D:/meeting/frontend/src/pages/ForgotPassword.jsx', 'utf8')
  assert.match(forgotSrc, /DEFAULT_RESET_COOLDOWN_SECONDS\s*=\s*60/)
  assert.match(forgotSrc, /setInterval/)
  assert.match(forgotSrc, /disabled=\{submitting \|\| isCoolingDown\}/)
  assert.match(forgotSrc, /status === 429/)
  assert.match(forgotSrc, /auth\.forgotPassword\.resendLinkIn/)
  assert.match(forgotSrc, /auth\.forgotPassword\.resendAvailableIn/)
  assert.match(forgotSrc, /auth\.forgotPassword\.resendLinkSubmit/)

  // Simulate active cooldown persisted across page refresh
  globalThis.sessionStorage.setItem(
    'mm_forgot_password_cooldown',
    JSON.stringify({
      email: 'keerthi@example.com',
      cooldownUntilMs: Date.now() + 45 * 1000,
    }),
  )
  const activeHtml = renderPage(bundleMod.ForgotPassword, '/forgot-password')
  assert.match(activeHtml, /value="keerthi@example\.com"/)
  assert.match(activeHtml, /Resend available in 4[45] seconds/)
  assert.match(activeHtml, /Resend link in 4[45]s/)
  assert.match(activeHtml, /disabled=""/)

  // Simulate finished cooldown -> button enabled and reads "Resend reset link"
  globalThis.sessionStorage.setItem(
    'mm_forgot_password_cooldown',
    JSON.stringify({
      email: 'keerthi@example.com',
      cooldownUntilMs: Date.now() - 2000,
    }),
  )
  const expiredHtml = renderPage(bundleMod.ForgotPassword, '/forgot-password')
  assert.match(expiredHtml, /Resend reset link/)
  assert.doesNotMatch(expiredHtml, /Resend available in/)
  assert.doesNotMatch(expiredHtml, /disabled=""/)

  globalThis.sessionStorage.removeItem('mm_forgot_password_cooldown')
})
