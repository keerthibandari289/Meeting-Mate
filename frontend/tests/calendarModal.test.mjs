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

  tempDir = fs.mkdtempSync(path.join('D:/meeting/frontend/tests', '.tmp-calmodal-'))
  const outfile = path.join(tempDir, 'calendar_modal_bundle.mjs')

  await build({
    stdin: {
      contents: `
        export { AuthProvider } from './src/context/AuthContext.jsx'
        export { LanguageProvider } from './src/context/LanguageContext.jsx'
        export { CalendarEventModal } from './src/components/calendar/CalendarEventModal.jsx'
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

function renderModal(props) {
  return renderToStaticMarkup(
    React.createElement(
      MemoryRouter,
      { initialEntries: ['/calendar'] },
      React.createElement(
        mod.AuthProvider,
        null,
        React.createElement(
          mod.LanguageProvider,
          null,
          React.createElement(mod.CalendarEventModal, props),
        ),
      ),
    ),
  )
}

test('CalendarEventModal source uses body portal, viewport fixed inset-0 overlay, 90dvh constraint, and scroll locking', () => {
  const modalSrc = fs.readFileSync(
    'D:/meeting/frontend/src/components/calendar/CalendarEventModal.jsx',
    'utf8',
  )
  const cssSrc = fs.readFileSync('D:/meeting/frontend/src/index.css', 'utf8')
  const layoutSrc = fs.readFileSync(
    'D:/meeting/frontend/src/components/layout/AppLayout.jsx',
    'utf8',
  )

  assert.match(modalSrc, /createPortal\(modalMarkup,\s*document\.body\)/)
  assert.match(modalSrc, /fixed inset-0 z-\[70\] flex items-center justify-center/)
  assert.match(modalSrc, /mm-modal-panel flex w-full max-w-lg flex-col overflow-hidden/)
  assert.match(modalSrc, /min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain/)
  assert.match(modalSrc, /\[data-app-scroll-container="true"\]/)
  assert.match(modalSrc, /htmlEl\.style\.overflow = 'hidden'/)
  assert.match(modalSrc, /bodyEl\.style\.overflow = 'hidden'/)

  // Backdrop must not add unintended click-to-close on the dialog root
  const backdropTag = modalSrc.match(/<div\s+role="dialog"[\s\S]*?>/)?.[0] || ''
  assert.ok(!backdropTag.includes('onClick'))

  // Animation must not leave a permanent transform containing block after completion
  assert.match(cssSrc, /\.mm-fade-up\s*\{[\s\S]*backwards;/)
  assert.match(cssSrc, /\.mm-modal-panel\s*\{[\s\S]*max-height:\s*90vh;[\s\S]*max-height:\s*90dvh;/)
  assert.match(layoutSrc, /data-app-scroll-container="true"/)
})

test('CalendarEventModal renders create and edit modes cleanly with accessible close button and all fields', () => {
  assert.equal(renderModal({ open: false }), '')

  const createHtml = renderModal({
    open: true,
    mode: 'create',
    defaultDate: '2026-12-09',
    defaultTimezone: 'Asia/Kolkata',
    meetings: [{ id: 93, title: 'Architecture Review' }],
    apiError: 'Sample error',
  })

  assert.match(createHtml, /role="dialog"/)
  assert.match(createHtml, /aria-modal="true"/)
  assert.match(createHtml, /id="calendar-event-modal-title"/)
  assert.match(createHtml, /id="calendar-event-title"/)
  assert.match(createHtml, /id="calendar-event-date"/)
  assert.match(createHtml, /id="calendar-event-start"/)
  assert.match(createHtml, /id="calendar-event-end"/)
  assert.match(createHtml, /id="calendar-event-status"/)
  assert.match(createHtml, /id="calendar-event-timezone"/)
  assert.match(createHtml, /id="calendar-event-meeting"/)
  assert.match(createHtml, /Architecture Review/)
  assert.match(createHtml, /id="calendar-event-description"/)
  assert.match(createHtml, /Sample error/)

  const editHtml = renderModal({
    open: true,
    mode: 'edit',
    initialEvent: {
      id: 1,
      title: 'Existing Sync',
      event_date: '2026-12-09',
      start_time: '10:00:00',
      end_time: '11:00:00',
      timezone: 'UTC',
      status: 'confirmed',
      meeting_id: 93,
      description: 'Agenda',
    },
  })
  assert.match(editHtml, /#93/)
  assert.ok(!editHtml.includes('id="calendar-event-meeting"'))
})
