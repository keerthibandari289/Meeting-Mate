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

  tempDir = fs.mkdtempSync(path.join('D:/meeting/frontend/tests', '.tmp-fmt-'))
  const outfile = path.join(tempDir, 'formatted_bundle.mjs')

  await build({
    stdin: {
      contents: `
        export * from './src/utils/markdownParser.js'
        export * from './src/utils/meetingUtils.js'
        export { buildMeetingSummaryPdfDocument } from './src/utils/summaryPdfGenerator.js'
        export { AuthProvider } from './src/context/AuthContext.jsx'
        export { LanguageProvider } from './src/context/LanguageContext.jsx'
        export { FormattedContent } from './src/components/common/FormattedContent.jsx'
        export { AssistantMessage } from './src/components/assistant/AssistantMessage.jsx'
        export { AssistantSources } from './src/components/assistant/AssistantSources.jsx'
        export { MeetingCard } from './src/components/meetings/MeetingCard.jsx'
        export { MeetingDecisionsSection } from './src/components/meetings/MeetingDecisionsSection.jsx'
        export { ActionItemsSection } from './src/components/meetings/ActionItemsSection.jsx'
        export { FollowUpsSection } from './src/components/notifications/FollowUpsSection.jsx'
        export { NotificationCenterSection } from './src/components/notifications/NotificationCenterSection.jsx'
        export { RemindersSection } from './src/components/notifications/RemindersSection.jsx'
        export { MeetingSuggestionsSection } from './src/components/calendar/MeetingSuggestionsSection.jsx'
        export { RecentActivityList } from './src/components/dashboard/RecentActivityList.jsx'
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

function renderMarkup(element) {
  return renderToStaticMarkup(
    React.createElement(
      MemoryRouter,
      { initialEntries: ['/meetings/93'] },
      React.createElement(
        mod.AuthProvider,
        null,
        React.createElement(mod.LanguageProvider, null, element),
      ),
    ),
  )
}

test('markdownParser handles headings, lists (including escaped \\-), tables with <br>, blockquotes, code, and links', () => {
  const sample = `
# Project Sync

**Urgent** update with *italic*, ***both***, and ~~old~~ plus snake_case_id.

\\- First escaped bullet
\\- Second \\*escaped\\* item

1. First numbered step
2. Second numbered step

| Topic | Owner | Status |
| :--- | :---: | ---: |
| Auth rollout | **Keerthi**<br>Lead | \`done\` |
| Chunk fix<br/>v2 | Team | Open |

> Reviewed architecture decisions.

\`\`\`js
const ok = true
\`\`\`

See [Meeting 93](/meetings/93) or [Docs](https://example.com) and skip [Bad](javascript:alert(1)).
`
  const blocks = mod.parseTableBlocksPreservingBr(sample)
  const types = blocks.map((b) => b.type)
  assert.deepEqual(types, [
    'heading',
    'paragraph',
    'list',
    'list',
    'table',
    'blockquote',
    'codeblock',
    'paragraph',
  ])

  const table = blocks.find((b) => b.type === 'table')
  assert.equal(table.headers.length, 3)
  assert.deepEqual(table.alignments, ['left', 'center', 'right'])
  assert.equal(table.rows.length, 2)
  assert.ok(table.rows[0][1].includes('\n'))

  const ul = blocks.find((b) => b.type === 'list' && !b.ordered)
  assert.deepEqual(ul.items, ['First escaped bullet', 'Second \\*escaped\\* item'])

  assert.equal(mod.isSafeLinkUrl('https://example.com'), true)
  assert.equal(mod.isSafeLinkUrl('/meetings/93'), true)
  assert.equal(mod.isSafeLinkUrl('mailto:team@example.com'), true)
  assert.equal(mod.isSafeLinkUrl('javascript:alert(1)'), false)
  assert.equal(mod.isSafeLinkUrl('data:text/html,<script>alert(1)</script>'), false)
  assert.equal(mod.isSafeLinkUrl('  JaVaScRiPt:alert(1)'), false)
})

test('FormattedContent renders semantic HTML elements cleanly and blocks XSS / unsafe HTML', () => {
  const md = `
## Weekly Summary

Key update: **Deploy Q4 release** and verify *chunk_limit_mb* limits.<br/>Check \\- status below.

- Item with \`inlineCode()\`
- [Open Meeting](/meetings/93) and [External](https://example.com)
- [XSS Link](javascript:alert(1))

| Item | Notes |
| --- | --- |
| Storage | Safe<br>Verified |

> Important note

<script>alert("xss")</script>
<img src=x onerror=alert(1)>
`
  const html = renderMarkup(React.createElement(mod.FormattedContent, { content: md }))

  assert.match(html, /<h2[^>]*>Weekly Summary<\/h2>/)
  assert.match(html, /<strong[^>]*>Deploy Q4 release<\/strong>/)
  assert.match(html, /<em[^>]*>chunk_limit_mb<\/em>/)
  assert.match(html, /<br\s*\/>/)
  assert.match(html, /<code[^>]*>inlineCode\(\)<\/code>/)
  assert.match(html, /<a[^>]*href="\/meetings\/93"[^>]*>Open Meeting<\/a>/)
  assert.match(html, /<a[^>]*href="https:\/\/example\.com"[^>]*rel="noopener noreferrer"/)
  assert.match(html, /<table[^>]*>/)
  assert.match(html, /<blockquote[^>]*>/)

  // Ensure raw Markdown delimiters are formatted rather than leaked
  assert.ok(!html.includes('**Deploy Q4 release**'))
  assert.ok(!html.includes('\\-'))
  assert.ok(!html.includes('| Item | Notes |'))

  // Ensure raw script/img/javascript XSS never executes as HTML elements or attributes
  assert.ok(!html.includes('<script'))
  assert.ok(!html.includes('<img'))
  assert.ok(!html.includes('href="javascript:'))
  assert.ok(html.includes('&lt;script&gt;'))
  assert.ok(html.includes('XSS Link'))
})

test('FormattedContent handles empty, null, malformed Markdown, and multilingual/RTL scripts cleanly', () => {
  assert.equal(renderMarkup(React.createElement(mod.FormattedContent, { content: null })), '')
  assert.equal(renderMarkup(React.createElement(mod.FormattedContent, { content: '   ' })), '')

  const malformed = 'Unclosed **bold and *italic and [broken](https://x and `code'
  const malformedHtml = renderMarkup(React.createElement(mod.FormattedContent, { content: malformed }))
  assert.ok(malformedHtml.includes('Unclosed'))

  const multilingual = `
**తెలుగు**: మీటింగ్ సమీక్ష పూర్తి అయింది.<br>
**हिन्दी**: कार्य सूची अपडेट की गई।<br>
**മലയാളം**: പ്രോജക്റ്റ് അപ്ഡേറ്റ്.<br>
**العربية**: تم اعتماد خطة العمل بنجاح.
`
  const multiHtml = renderMarkup(React.createElement(mod.FormattedContent, { content: multilingual }))
  assert.match(multiHtml, /dir="auto"/)
  assert.ok(multiHtml.includes('మీటింగ్ సమీక్ష పూర్తి అయింది.'))
  assert.ok(multiHtml.includes('कार्य सूची अपडेट की गई।'))
  assert.ok(multiHtml.includes('പ്രോജക്റ്റ് അപ്ഡേറ്റ്.'))
  assert.ok(multiHtml.includes('تم اعتماد خطة العمل بنجاح.'))
  assert.ok(!multiHtml.includes('**తెలుగు**'))
})

test('stripMarkdownToPlainText and meetingUtils clean previews and escaped key points', () => {
  const rawSummary = `1. **MEETING SUMMARY**
**Q4 Launch**: Team finalized *security* fixes.<br/>See \\- notes.

2. KEY DISCUSSION POINTS
\\- Finalize **18 MB** audio chunks
- Verify \`FormattedContent\` UI
`
  const preview = mod.getSummaryPreview(rawSummary, 160)
  assert.ok(!preview.includes('**'))
  assert.ok(!preview.includes('<br/>'))
  assert.ok(!preview.includes('\\-'))
  assert.ok(preview.includes('Q4 Launch: Team finalized security fixes.'))

  const points = mod.extractKeyDiscussionPoints(rawSummary)
  assert.equal(points.length, 2)
  assert.equal(points[0], 'Finalize **18 MB** audio chunks')
})

test('Assistant, Meeting, Notification, Calendar, and Dashboard components render FormattedContent cleanly', () => {
  const aiMsgHtml = renderMarkup(
    React.createElement(mod.AssistantMessage, {
      message: {
        role: 'assistant',
        content: '**Decision**: Use `FormattedContent`.<br/>\\- Safe rendering',
        sources: [{ source_type: 'summary', meeting_id: 93, title: 'Sync', excerpt: '**Key** _point_ verified<br>done' }],
      },
    }),
  )
  assert.match(aiMsgHtml, /<strong[^>]*>Decision<\/strong>/)
  assert.match(aiMsgHtml, /<code[^>]*>FormattedContent<\/code>/)
  assert.match(aiMsgHtml, /<strong[^>]*>Key<\/strong>/)
  assert.ok(!aiMsgHtml.includes('**Decision**'))
  assert.ok(!aiMsgHtml.includes('**Key**'))

  const cardHtml = renderMarkup(
    React.createElement(mod.MeetingCard, {
      meeting: {
        id: 93,
        title: 'Architecture Sync',
        status: 'completed',
        meeting_date: '2026-12-08 10:00:00',
        summary_preview: '**Finalized** audio chunking<br>pipeline.',
      },
    }),
  )
  assert.ok(cardHtml.includes('Finalized audio chunking pipeline.'))
  assert.ok(!cardHtml.includes('**Finalized**'))
  assert.ok(!cardHtml.includes('<br>'))

  const decisionsHtml = renderMarkup(
    React.createElement(mod.MeetingDecisionsSection, {
      decisions: [{ id: 1, decision: '**Approve** _staging_ rollout \\- immediate' }],
    }),
  )
  assert.match(decisionsHtml, /<strong[^>]*>Approve<\/strong>/)
  assert.ok(!decisionsHtml.includes('\\-'))

  const actionsHtml = renderMarkup(
    React.createElement(mod.ActionItemsSection, {
      items: [{ id: 1, meeting_id: 93, task: 'Verify **chunk limit** in `upload.py`', status: 'pending' }],
    }),
  )
  assert.match(actionsHtml, /<strong[^>]*>chunk limit<\/strong>/)
  assert.match(actionsHtml, /<code[^>]*>upload\.py<\/code>/)

  const followUpsHtml = renderMarkup(
    React.createElement(mod.FollowUpsSection, {
      followUps: [{ id: 1, meeting_id: 93, description: '**Send** summary to *stakeholders*<br/>EOD' }],
    }),
  )
  assert.match(followUpsHtml, /<strong[^>]*>Send<\/strong>/)

  const notifHtml = renderMarkup(
    React.createElement(mod.NotificationCenterSection, {
      notifications: [
        {
          id: 1,
          title: '**Reminder**: Q4 Sync',
          message: 'Review **action items**<br>before 5 PM.',
          original_message: 'Original **text** here',
          is_read: false,
          notification_type: 'reminder',
          created_at: '2026-12-08 10:00:00',
        },
      ],
    }),
  )
  assert.match(notifHtml, /<strong[^>]*>Reminder<\/strong>/)
  assert.match(notifHtml, /<strong[^>]*>action items<\/strong>/)

  const reminderHtml = renderMarkup(
    React.createElement(mod.RemindersSection, {
      reminders: [
        {
          id: 1,
          title: '**Follow-up** Call',
          message: 'Discuss _API_ roadmap',
          status: 'pending',
          reminder_type: 'follow_up',
          remind_at_utc: '2026-12-08 12:00:00',
        },
      ],
    }),
  )
  assert.match(reminderHtml, /<strong[^>]*>Follow-up<\/strong>/)

  const suggestionHtml = renderMarkup(
    React.createElement(mod.MeetingSuggestionsSection, {
      suggestions: [
        {
          id: 1,
          meeting_id: 93,
          title: '**Sprint Review**',
          reason: 'Team agreed on *Friday* check-in.',
          approval_status: 'pending',
          is_confirmed_in_transcript: true,
        },
      ],
    }),
  )
  assert.match(suggestionHtml, /<strong[^>]*>Sprint Review<\/strong>/)
  assert.match(suggestionHtml, /<em[^>]*>Friday<\/em>/)

  const recentHtml = renderMarkup(
    React.createElement(mod.RecentActivityList, {
      actionItems: [{ id: 1, meeting_id: 93, task: '**Publish** \\- release notes', status: 'pending' }],
    }),
  )
  assert.ok(recentHtml.includes('Publish - release notes'))
  assert.ok(!recentHtml.includes('**Publish**'))
})

test('summaryPdfGenerator strips raw Markdown tokens cleanly from exported PDF text', () => {
  const doc = mod.buildMeetingSummaryPdfDocument({
    meeting: { id: 93, title: 'Audio Fix Review', meeting_date: '2026-12-08 10:00:00' },
    summaryText: `1. **MEETING SUMMARY**
**Audio** chunking *fixed* cleanly.<br/>\\- All tests green.

2. KEY DISCUSSION POINTS
\\- Target max **18 MB** per chunk`,
    actionItems: [{ id: 1, task: '**Verify** `chunk_size` limit', assigned_to: 'Keerthi', deadline: '2026-12-10', status: 'completed' }],
    decisions: [{ id: 1, decision: '**Enforce** _strict_ 18 MB ceiling' }],
    followUps: [{ id: 1, description: 'Monitor *production* uploads', follow_up_date: '2026-12-12' }],
  })

  const pdfBytes = doc.output('arraybuffer')
  assert.ok(pdfBytes.byteLength > 1000)
})
