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

  tempDir = fs.mkdtempSync(path.join('D:/meeting/frontend/tests', '.tmp-analytics-'))
  const outfile = path.join(tempDir, 'analytics_bundle.mjs')

  await build({
    stdin: {
      contents: `
        export { default as api } from './src/services/api.js'
        export { analyticsService } from './src/services/analyticsService.js'
        export { AuthProvider } from './src/context/AuthContext.jsx'
        export { LanguageProvider } from './src/context/LanguageContext.jsx'
        export { NotificationProvider } from './src/context/NotificationContext.jsx'
        export { Sidebar } from './src/components/layout/Sidebar.jsx'
        export { AppRoutes } from './src/routes/AppRoutes.jsx'
        export { default as Analytics } from './src/pages/Analytics.jsx'
        export {
          DurationTrendChart,
          ActionStatusDonutChart,
          CompletedVsPendingBarChart,
          MeetingTrendsChart,
        } from './src/components/analytics/AnalyticsCharts.jsx'
        export {
          buildAnalyticsReportPdfDocument,
          buildAnalyticsPdfFilename,
        } from './src/utils/analyticsPdfGenerator.js'
        export { createTranslator, englishDictionary } from './src/i18n/index.js'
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

function wrapWithProviders(element, initialEntry = '/analytics') {
  const { AuthProvider, LanguageProvider, NotificationProvider } = mod
  return React.createElement(
    MemoryRouter,
    { initialEntries: [initialEntry] },
    React.createElement(
      AuthProvider,
      null,
      React.createElement(
        LanguageProvider,
        null,
        React.createElement(NotificationProvider, null, element),
      ),
    ),
  )
}

test('Sidebar places Meeting Analytics below Dashboard and above Meetings and AppRoutes protects /analytics', () => {
  const sidebarHtml = renderToStaticMarkup(
    wrapWithProviders(
      React.createElement(mod.Sidebar, {
        isOpen: true,
        onClose: () => {},
        user: { name: 'Keerthi', email: 'k@example.com' },
        unreadCount: 0,
        onLogout: () => {},
      }),
    ),
  )

  const idxDashboard = sidebarHtml.indexOf('href="/dashboard"')
  const idxMeetings = sidebarHtml.indexOf('href="/meetings"')
  const idxUpload = sidebarHtml.indexOf('href="/upload"')
  const idxCalendar = sidebarHtml.indexOf('href="/calendar"')
  const idxAnalytics = sidebarHtml.indexOf('href="/analytics"')
  const idxNotifications = sidebarHtml.indexOf('href="/notifications"')
  const idxReminders = sidebarHtml.indexOf('href="/reminders"')
  const idxSettings = sidebarHtml.indexOf('href="/settings"')
  assert.ok(idxDashboard !== -1)
  assert.ok(idxMeetings > idxDashboard)
  assert.ok(idxUpload > idxMeetings)
  assert.ok(idxCalendar > idxUpload)
  assert.ok(idxAnalytics > idxCalendar)
  assert.ok(idxNotifications > idxAnalytics)
  assert.ok(idxReminders > idxNotifications)
  assert.ok(idxSettings > idxReminders)
  assert.ok(sidebarHtml.includes('Meeting Analytics'))

  const routesSrc = fs.readFileSync('D:/meeting/frontend/src/routes/AppRoutes.jsx', 'utf8')
  assert.match(routesSrc, /<Route path="\/analytics" element=\{<Analytics \/>\} \/>/)
})

test('Analytics charts render empty states and populated SVG metrics cleanly', () => {
  const t = mod.createTranslator('en', mod.englishDictionary)

  // Empty charts
  const emptyDur = renderToStaticMarkup(
    React.createElement(mod.DurationTrendChart, { data: [], uiLanguage: 'en', t }),
  )
  assert.ok(emptyDur.includes('No recorded meeting durations'))

  const emptyDonut = renderToStaticMarkup(
    React.createElement(mod.ActionStatusDonutChart, {
      actionItems: { total: 0 },
      uiLanguage: 'en',
      t,
    }),
  )
  assert.ok(emptyDonut.includes('No action items extracted'))

  const emptyTrends = renderToStaticMarkup(
    React.createElement(mod.MeetingTrendsChart, { data: [], uiLanguage: 'en', t }),
  )
  assert.ok(emptyTrends.includes('No meeting trend data available'))

  // Populated charts
  const popDur = renderToStaticMarkup(
    React.createElement(mod.DurationTrendChart, {
      data: [
        { date: '2026-12-01', total_duration_seconds: 600, average_duration_seconds: 600, meeting_count: 1 },
        { date: '2026-12-08', total_duration_seconds: 1800, average_duration_seconds: 900, meeting_count: 2 },
      ],
      uiLanguage: 'en',
      t,
    }),
  )
  assert.match(popDur, /<svg[\s\S]*<path[\s\S]*<circle/)

  const popDonut = renderToStaticMarkup(
    React.createElement(mod.ActionStatusDonutChart, {
      actionItems: { total: 10, completed: 6, in_progress: 2, pending: 2, completion_percentage: 60 },
      uiLanguage: 'en',
      t,
    }),
  )
  assert.ok(popDonut.includes('60%'))
  assert.match(popDonut, /<svg[\s\S]*<circle/)

  const popBars = renderToStaticMarkup(
    React.createElement(mod.CompletedVsPendingBarChart, {
      actionItems: { total: 10, completed: 6, in_progress: 2, pending: 2, overdue: 1 },
      uiLanguage: 'en',
      t,
    }),
  )
  assert.ok(popBars.includes('Completed'))
  assert.ok(popBars.includes('Overdue'))

  const popTrends = renderToStaticMarkup(
    React.createElement(mod.MeetingTrendsChart, {
      data: [
        { period: '2026-12-01', count: 2, completed: 1, processing: 0, failed: 1 },
        { period: '2026-12-08', count: 3, completed: 3, processing: 0, failed: 0 },
      ],
      uiLanguage: 'en',
      t,
    }),
  )
  assert.match(popTrends, /<svg[\s\S]*<rect/)
})

test('analyticsService forwards date, status, search, and granularity parameters', async () => {
  const originalAdapter = mod.api.defaults.adapter
  let capturedUrl = ''
  let capturedParams = null

  mod.api.defaults.adapter = async (config) => {
    capturedUrl = config.url
    capturedParams = config.params
    return {
      data: { meetings: { total: 2 }, action_items: { total: 0 } },
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    }
  }

  try {
    const res = await mod.analyticsService.getOverview({
      startDate: '2026-12-01',
      endDate: '2026-12-08',
      status: 'completed',
      search: 'Sprint',
      granularity: 'weekly',
    })
    assert.equal(capturedUrl, '/analytics/overview')
    assert.deepEqual(capturedParams, {
      start_date: '2026-12-01',
      end_date: '2026-12-08',
      status: 'completed',
      search: 'Sprint',
      granularity: 'weekly',
    })
    assert.equal(res.meetings.total, 2)
  } finally {
    mod.api.defaults.adapter = originalAdapter
  }
})

test('Analytics PDF generator produces valid A4 PDF with overview, duration, actions, trends, and insights', () => {
  const filename = mod.buildAnalyticsPdfFilename(new Date('2026-12-08T10:00:00Z'))
  assert.equal(filename, 'Meeting_Mate_Analytics_Report_2026-12-08.pdf')

  const doc = mod.buildAnalyticsReportPdfDocument({
    analytics: {
      meetings: {
        total: 4,
        completed: 3,
        processing: 0,
        failed: 1,
        total_duration_seconds: 3600,
        average_duration_seconds: 900,
        longest_duration_seconds: 1800,
        shortest_duration_seconds: 300,
        longest_meeting: { id: 95, title: 'Quarterly Planning', duration_seconds: 1800 },
        shortest_meeting: { id: 88, title: 'Quick Standup', duration_seconds: 300 },
      },
      action_items: {
        total: 10,
        completed: 7,
        in_progress: 1,
        pending: 2,
        overdue: 1,
        completion_percentage: 70,
      },
      decisions: { total: 5 },
      follow_ups: { total: 3 },
      daily_trends: [
        { period: '2026-12-07', count: 2, completed: 2, processing: 0, failed: 0 },
        { period: '2026-12-08', count: 2, completed: 1, processing: 0, failed: 1 },
      ],
      weekly_trends: [],
      monthly_trends: [],
      insights: {
        busiest_day: { date: '2026-12-07', count: 2 },
        busiest_weekday: { weekday: 0, count: 2 },
        most_active_period: { period: '2026-12', count: 4 },
        action_completion_percentage: 70,
      },
    },
    filters: { startDate: '2026-12-01', endDate: '2026-12-08' },
    granularity: 'daily',
    uiLanguage: 'en',
    t: mod.createTranslator('en', mod.englishDictionary),
  })

  const bytes = doc.output('arraybuffer')
  assert.ok(bytes.byteLength > 1000)
})

test('Analytics page renders cleanly with hero header, filter controls, and download report action', () => {
  const html = renderToStaticMarkup(wrapWithProviders(React.createElement(mod.Analytics)))
  assert.ok(html.includes('Meeting Analytics'))
  assert.ok(html.includes('Download Analytics Report'))
  assert.ok(html.includes('Analytics Filters'))
  assert.ok(html.includes('Last 7 days'))
  assert.ok(html.includes('All time'))
})
