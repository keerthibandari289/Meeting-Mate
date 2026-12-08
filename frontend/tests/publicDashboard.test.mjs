import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test, { after, before } from 'node:test'
import { pathToFileURL } from 'node:url'
import { build } from 'esbuild'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'

let tempDir
let mod

function createMemoryStorage() {
  const store = new Map()
  return {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  }
}

before(async () => {
  globalThis.localStorage = createMemoryStorage()
  globalThis.sessionStorage = createMemoryStorage()

  tempDir = fs.mkdtempSync(path.join('D:/meeting/frontend/tests', '.tmp-pub-zero-'))
  const outfile = path.join(tempDir, 'public_zero_bundle.mjs')

  await build({
    stdin: {
      contents: `
        export { AuthProvider } from './src/context/AuthContext.jsx'
        export { LanguageProvider } from './src/context/LanguageContext.jsx'
        export { NotificationProvider } from './src/context/NotificationContext.jsx'
        export { Sidebar } from './src/components/layout/Sidebar.jsx'
        export { TopNavbar } from './src/components/layout/TopNavbar.jsx'
        export { AppLayout } from './src/components/layout/AppLayout.jsx'
        export { default as Dashboard } from './src/pages/Dashboard.jsx'
        export { default as Meetings } from './src/pages/Meetings.jsx'
        export { default as UploadMeeting } from './src/pages/UploadMeeting.jsx'
        export { default as Calendar } from './src/pages/Calendar.jsx'
        export { default as Analytics } from './src/pages/Analytics.jsx'
        export { default as Notifications } from './src/pages/Notifications.jsx'
        export { default as Settings } from './src/pages/Settings.jsx'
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

  mod = await import(pathToFileURL(outfile).href)
})

after(() => {
  if (tempDir) {
    fs.rmSync(tempDir, { recursive: true, force: true })
  }
})

function wrap(element, initialEntry = '/') {
  return React.createElement(
    MemoryRouter,
    { initialEntries: [initialEntry] },
    React.createElement(
      mod.AuthProvider,
      null,
      React.createElement(
        mod.LanguageProvider,
        null,
        React.createElement(mod.NotificationProvider, null, element),
      ),
    ),
  )
}

test('Only ONE Login button appears (in Sidebar bottom), never in TopNavbar', () => {
  globalThis.localStorage.removeItem('meeting_mate_access_token')
  globalThis.sessionStorage.removeItem('meeting_mate_access_token')

  const sidebarHtml = renderToStaticMarkup(
    wrap(
      React.createElement(mod.Sidebar, {
        isOpen: true,
        onClose: () => {},
        user: null,
        isAuthenticated: false,
        unreadCount: 0,
        onLogout: () => {},
      }),
    ),
  )

  const expectedHrefs = [
    '/dashboard',
    '/meetings',
    '/upload',
    '/calendar',
    '/analytics',
    '/notifications',
    '/reminders',
    '/settings',
  ]
  let lastIndex = -1
  for (const href of expectedHrefs) {
    const idx = sidebarHtml.indexOf(`href="${href}"`)
    assert.ok(idx > lastIndex, `Expected nav link ${href} in order`)
    lastIndex = idx
  }
  assert.match(sidebarHtml, /data-testid="sidebar-login-button"/)
  assert.match(sidebarHtml, /href="\/login"/)
  assert.match(sidebarHtml, /<span>Login<\/span>/)

  const topbarHtml = renderToStaticMarkup(
    wrap(
      React.createElement(mod.TopNavbar, {
        title: 'Dashboard',
        onOpenSidebar: () => {},
        unreadCount: 0,
        backendStatus: 'ok',
        user: null,
        isAuthenticated: false,
      }),
    ),
  )
  assert.doesNotMatch(topbarHtml, /href="\/login"/)
  assert.doesNotMatch(topbarHtml, />Login</)
  assert.doesNotMatch(topbarHtml, /href="\/settings"/)

  // Combined AppLayout renders exactly ONE Login link across sidebar + navbar
  const layoutHtml = renderToStaticMarkup(wrap(React.createElement(mod.AppLayout), '/'))
  const loginMatches = layoutHtml.match(/href="\/login"/g) || []
  assert.equal(loginMatches.length, 1)
})

test('Authenticated Sidebar shows real user name and Sign out without Login button', () => {
  const html = renderToStaticMarkup(
    wrap(
      React.createElement(mod.Sidebar, {
        isOpen: true,
        onClose: () => {},
        user: { id: 11, name: 'Keerthi Sharma', email: 'keerthi@example.com' },
        isAuthenticated: true,
        unreadCount: 2,
        onLogout: () => {},
      }),
    ),
  )

  assert.ok(html.includes('Keerthi Sharma'))
  assert.ok(html.includes('keerthi@example.com'))
  assert.ok(html.includes('Sign out'))
  assert.doesNotMatch(html, /data-testid="sidebar-login-button"/)
})

test('Unauthenticated Dashboard, Meetings, Upload, Calendar, Analytics, Notifications, Reminders, and Settings render zero/empty states with no demo data', () => {
  globalThis.localStorage.removeItem('meeting_mate_access_token')
  globalThis.sessionStorage.removeItem('meeting_mate_access_token')

  const dashHtml = renderToStaticMarkup(wrap(React.createElement(mod.Dashboard), '/'))
  assert.ok(dashHtml.includes('Welcome to Meeting Mate'))
  assert.ok(dashHtml.includes('No meetings uploaded yet.'))
  assert.ok(dashHtml.includes('No recent activity.'))
  assert.doesNotMatch(dashHtml, /\(Demo\)/i)
  assert.doesNotMatch(dashHtml, /DemoModeBanner/i)

  const meetingsHtml = renderToStaticMarkup(wrap(React.createElement(mod.Meetings), '/meetings'))
  assert.ok(meetingsHtml.includes('No meetings yet'))
  assert.ok(meetingsHtml.includes('Upload Meeting'))
  assert.doesNotMatch(meetingsHtml, /\(Demo\)/i)

  const uploadHtml = renderToStaticMarkup(wrap(React.createElement(mod.UploadMeeting), '/upload'))
  assert.ok(uploadHtml.includes('Upload New Meeting'))
  assert.ok(uploadHtml.includes('Drag and drop your meeting audio'))

  const calHtml = renderToStaticMarkup(wrap(React.createElement(mod.Calendar), '/calendar'))
  assert.ok(calHtml.includes('Calendar &amp; AI Suggestions'))
  assert.doesNotMatch(calHtml, /Demo Sprint Planning/i)

  const analyticsHtml = renderToStaticMarkup(wrap(React.createElement(mod.Analytics), '/analytics'))
  assert.ok(analyticsHtml.includes('Meeting Analytics'))
  assert.ok(analyticsHtml.includes('No recorded meeting durations'))
  assert.ok(analyticsHtml.includes('No action items extracted'))
  assert.ok(analyticsHtml.includes('No meeting trend data available'))
  assert.doesNotMatch(analyticsHtml, /\(Demo\)/i)

  const notifHtml = renderToStaticMarkup(
    wrap(React.createElement(mod.Notifications, { initialSection: 'notifications' }), '/notifications'),
  )
  assert.ok(notifHtml.includes('Notifications'))
  assert.doesNotMatch(notifHtml, /Demo Action Reminder/i)

  const remHtml = renderToStaticMarkup(
    wrap(React.createElement(mod.Notifications, { initialSection: 'reminders' }), '/reminders'),
  )
  assert.ok(remHtml.includes('Reminders'))
  assert.doesNotMatch(remHtml, /Demo Follow-up/i)

  const settingsHtml = renderToStaticMarkup(wrap(React.createElement(mod.Settings), '/settings'))
  assert.ok(settingsHtml.includes('Not signed in'))
})

test('AppRoutes exposes all 8 sidebar pages publicly without redirect, protects /meetings/:id, and unauthenticated actions show inline messages without auto-redirect', () => {
  const routesSrc = fs.readFileSync('D:/meeting/frontend/src/routes/AppRoutes.jsx', 'utf8')
  const layoutSrc = fs.readFileSync('D:/meeting/frontend/src/components/layout/AppLayout.jsx', 'utf8')

  for (const p of ['/', '/dashboard', '/meetings', '/upload', '/calendar', '/analytics', '/notifications', '/reminders', '/settings']) {
    assert.ok(routesSrc.includes(`path="${p}"`), `Expected public route ${p}`)
  }
  assert.match(routesSrc, /<Route element=\{<ProtectedRoute \/>\}>\s*<Route path="\/meetings\/:id"/)
  assert.match(layoutSrc, /navigate\('\/',\s*\{\s*replace:\s*true\s*\}\)/)

  // Verify Upload, Calendar, Analytics, Notifications, Settings, Security show inline login messages instead of calling navigate('/login') on action
  for (const [relPath, key] of [
    ['src/pages/UploadMeeting.jsx', 'upload.loginRequired'],
    ['src/pages/Calendar.jsx', 'calendar.loginRequired'],
    ['src/pages/Analytics.jsx', 'analytics.reportLoginRequired'],
    ['src/pages/Notifications.jsx', 'notifications.loginRequired'],
    ['src/pages/Settings.jsx', 'settings.loginRequired'],
    ['src/components/settings/AccountSecurityCard.jsx', 'settings.security.loginRequired'],
  ]) {
    const src = fs.readFileSync(`D:/meeting/frontend/${relPath}`, 'utf8')
    assert.ok(src.includes(key), `${relPath} must use message key ${key}`)
    assert.doesNotMatch(src, /navigate\('\/login'/, `${relPath} must show message rather than auto-redirecting`)
  }
})
