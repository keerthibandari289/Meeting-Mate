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
        export { default as UpdatePassword } from './src/pages/UpdatePassword.jsx'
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

test('Register page renders Name, Work Email, optional Mobile Number, Preferred Language, Password & Confirm Password', () => {
  const html = renderPage(bundleMod.Register, '/register')

  assert.match(html, /id="register-name"/)
  assert.match(html, /id="register-email"/)
  assert.match(html, /id="register-mobile"/)
  assert.match(html, /id="register-language"/)
  assert.match(html, /id="register-password"/)
  assert.match(html, /id="register-confirm-password"/)
  assert.match(html, /Create account/)

  assert.doesNotMatch(html, /register-otp/i)
  assert.doesNotMatch(html, /Forgot Password/i)
  assert.doesNotMatch(html, /SMS/i)
})

test('Login page renders Email, Password, Remember Me, Update Password link & Create Account link with zero Forgot Password link', () => {
  const html = renderPage(bundleMod.Login, {
    pathname: '/login',
    state: { statusMessage: 'auth.forgotPassword.resetSuccess' },
  })

  assert.match(html, /id="login-email"/)
  assert.match(html, /id="login-password"/)
  assert.match(html, /id="login-remember-me"/)
  assert.match(html, /href="\/update-password"/)
  assert.match(html, /Update password|Update Password/)
  assert.match(html, /href="\/register"/)
  assert.match(html, /Password updated successfully\. Sign in with your new password\./)
  assert.doesNotMatch(html, /href="\/forgot-password"/)
  assert.doesNotMatch(html, /Forgot password\?/i)
})

test('UpdatePassword page renders Registered Email, Current Password, New Password, Confirm New Password and redirects to /login', () => {
  const html = renderPage(bundleMod.UpdatePassword, '/update-password')

  assert.match(html, /id="update-email"/)
  assert.match(html, /id="update-current-password"/)
  assert.match(html, /id="update-new-password"/)
  assert.match(html, /id="update-confirm-password"/)
  assert.match(html, /Update password|Update Password/)
  assert.match(html, /href="\/login"/)

  const source = fs.readFileSync('D:/meeting/frontend/src/pages/UpdatePassword.jsx', 'utf8')
  assert.match(source, /authService\.updatePassword/)
  assert.match(source, /navigate\('\/login'/)
  assert.match(source, /logout\(\)/)
})

test('AccountSecurityCard renders Update Password form cleanly with zero Recovery Mobile Number UI', () => {
  const html = renderPage(bundleMod.AccountSecurityCard, '/settings')

  assert.match(html, /Update Password/)
  assert.match(html, /id="settings-current-password"/)
  assert.match(html, /id="settings-new-password"/)
  assert.match(html, /id="settings-confirm-password"/)
  assert.match(html, /Update password/)

  assert.doesNotMatch(html, /Recovery Mobile/i)
  assert.doesNotMatch(html, /settings-recovery-mobile/i)
  assert.doesNotMatch(html, /Save mobile number/i)
  assert.doesNotMatch(html, /Forgot Password/i)
  assert.doesNotMatch(html, /OTP/i)
})

test('AppRoutes exposes /login, /register, /update-password, /settings and omits /forgot-password, /reset-password, and /verify-otp', () => {
  const routesSource = fs.readFileSync('D:/meeting/frontend/src/routes/AppRoutes.jsx', 'utf8')
  assert.match(routesSource, /path="\/login"/)
  assert.match(routesSource, /path="\/register"/)
  assert.match(routesSource, /path="\/update-password"/)
  assert.match(routesSource, /path="\/settings"/)
  assert.doesNotMatch(routesSource, /\/forgot-password/)
  assert.doesNotMatch(routesSource, /\/reset-password/)
  assert.doesNotMatch(routesSource, /\/verify-otp/)
})

test('authService supports register, updatePassword, setAccountPassword cleanly without recovery-mobile or OTP helpers', async () => {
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
    assert.equal('getMobileStatus' in authService, false)
    assert.equal('updateMobileNumber' in authService, false)
    assert.equal('forgotPassword' in authService, false)
    assert.equal('validateResetToken' in authService, false)
    assert.equal('resetPassword' in authService, false)
    assert.equal('sendForgotPasswordOtp' in authService, false)
    assert.equal('verifyForgotPasswordOtp' in authService, false)
    assert.equal('validateOtpResetToken' in authService, false)
    assert.equal('resetPasswordWithOtp' in authService, false)

    await authService.register({
      name: 'Keerthi',
      email: 'keerthi@example.com',
      password: 'StrongPassword123!',
      confirm_password: 'StrongPassword123!',
      preferred_language: 'te',
      timezone: 'Asia/Kolkata',
    })
    await authService.register({
      name: 'Keerthi Mobile',
      email: 'keerthi.m@example.com',
      password: 'StrongPassword123!',
      confirm_password: 'StrongPassword123!',
      preferred_language: 'en',
      timezone: 'UTC',
      mobile_number: '+919876543210',
    })
    await authService.updatePassword({
      email: 'keerthi@example.com',
      current_password: 'StrongPassword123!',
      new_password: 'UpdatedPassword789!',
      confirm_password: 'UpdatedPassword789!',
    })
    await authService.setAccountPassword({
      current_password: 'UpdatedPassword789!',
      new_password: 'EvenNewerPassword999!',
      confirm_password: 'EvenNewerPassword999!',
    })

    assert.equal(calls.length, 4)
    assert.equal(calls[0].url, '/auth/register')
    assert.equal('mobile_number' in calls[0].data, false)
    assert.equal(calls[1].url, '/auth/register')
    assert.equal(calls[1].data.mobile_number, '+919876543210')
    assert.deepEqual(calls[2], {
      method: 'POST',
      url: '/auth/password/update',
      params: undefined,
      data: {
        email: 'keerthi@example.com',
        current_password: 'StrongPassword123!',
        new_password: 'UpdatedPassword789!',
        confirm_password: 'UpdatedPassword789!',
      },
    })
    assert.deepEqual(calls[3], {
      method: 'POST',
      url: '/auth/password/set',
      params: undefined,
      data: {
        new_password: 'EvenNewerPassword999!',
        confirm_password: 'EvenNewerPassword999!',
        current_password: 'UpdatedPassword789!',
      },
    })
  } finally {
    api.defaults.adapter = originalAdapter
  }
})
