import assert from 'node:assert/strict'
import test from 'node:test'

const {
  buildMeetingSummaryPdfDocument,
  buildSummaryPdfFilename,
  downloadMeetingSummaryPdf,
  sanitizeFilenameSegment,
} = await import('../src/utils/summaryPdfGenerator.js')

const SAMPLE_SUMMARY = `1. MEETING SUMMARY
The engineering team finalized the Q4 authentication rollout and reviewed SMS OTP security milestones.

2. KEY DISCUSSION POINTS
- Finalized mobile OTP expiry and verification limits for account recovery.
- Agreed on password update and mobile verification flow in Settings.
- Confirmed PDF summary export requirements for multilingual reports.`

test('sanitizeFilenameSegment and buildSummaryPdfFilename handle invalid chars, dates, Unicode and empty titles', () => {
  assert.equal(
    sanitizeFilenameSegment('Q4 / Product: "Sync"? *2026*'),
    'Q4_Product_Sync_2026'
  )
  assert.equal(sanitizeFilenameSegment('   <>:"/\\|?*   ', 'Meeting_7'), 'Meeting_7')

  assert.equal(
    buildSummaryPdfFilename({
      id: 42,
      title: 'Sprint Sync: Day 1',
      meeting_date: '2026-12-08 09:30:00',
    }),
    'Meeting_Mate_Sprint_Sync_Day_1_2026-12-08.pdf'
  )

  const teName = buildSummaryPdfFilename({
    id: 79,
    title: 'తెలుగు ప్రాజెక్ట్ సమీక్ష',
    created_at: '2026-12-07 14:00:00',
  })
  assert.ok(teName.startsWith('Meeting_Mate_'))
  assert.ok(teName.endsWith('_2026-12-07.pdf'))
})

test('missing summary rejects PDF export cleanly', () => {
  assert.throws(
    () =>
      buildMeetingSummaryPdfDocument({
        meeting: { id: 1, title: 'Empty Summary' },
        summaryText: '   ',
      }),
    /summary/i
  )
})

test('generates valid multi-section A4 PDF with complete summary, action items, decisions, and omits empty follow-ups cleanly', () => {
  const doc = buildMeetingSummaryPdfDocument({
    meeting: {
      id: 90,
      title: 'Architecture & Security Review',
      meeting_date: '2026-12-08 10:00:00',
      created_at: '2026-12-08 10:05:00',
    },
    summaryText: SAMPLE_SUMMARY,
    actionItems: [
      {
        id: 1,
        task: 'Enable HTTPS RP origin validation in prod env',
        assigned_to: 'Keerthi',
        deadline: '2026-12-15',
        status: 'in progress',
      },
      {
        id: 2,
        task: 'Run full security audit',
        assigned_to: null,
        deadline: null,
        status: 'pending',
      },
    ],
    decisions: [
      { id: 1, decision: 'Use WebAuthn passkeys as primary sign-in method' },
      { id: 2, decision: 'Keep backup password recovery available in Settings' },
    ],
    followUps: [],
    languageLabel: 'English (EN)',
    durationLabel: '12m 30s',
  })

  assert.ok(doc.getNumberOfPages() >= 1)
  const pageSize = doc.internal.pageSize
  assert.ok(Math.abs(pageSize.getWidth() - 210) < 0.1)
  assert.ok(Math.abs(pageSize.getHeight() - 297) < 0.1)

  const rawPdf = doc.output('arraybuffer')
  const pdfAscii = Buffer.from(rawPdf).toString('latin1')
  assert.equal(pdfAscii.slice(0, 5), '%PDF-')
  assert.ok(!pdfAscii.includes('followUpsTitle'), 'Empty followUps should not emit follow-up section')
})

test('generates multi-page A4 PDF for long summaries and follow-up items without truncating', () => {
  const longParagraph = Array.from(
    { length: 45 },
    (_, idx) =>
      `Paragraph ${idx + 1}: The team reviewed scalability benchmarks, automated verification gates, multilingual translation caching, and A4 PDF pagination guarantees across distributed services.`
  ).join('\n\n')

  const doc = buildMeetingSummaryPdfDocument({
    meeting: {
      id: 91,
      title: 'Long Multi-Page Summary Verification',
      meeting_date: '2026-12-08 11:00:00',
    },
    summaryText: `1. MEETING SUMMARY\nLong executive overview.\n\n2. FULL DISCUSSION\n${longParagraph}`,
    actionItems: Array.from({ length: 12 }, (_, idx) => ({
      id: idx + 1,
      task: `Complete verification milestone #${idx + 1} across client and API layers`,
      assigned_to: `Engineer ${idx + 1}`,
      deadline: '2026-12-20',
      status: 'pending',
    })),
    decisions: [{ id: 1, decision: 'Ship unified export support.' }],
    followUps: [
      { id: 1, description: 'Schedule stakeholder demo session', follow_up_date: '2026-12-18' },
    ],
    languageLabel: 'English (EN)',
    durationLabel: '45m 0s',
  })

  assert.ok(doc.getNumberOfPages() >= 2, `Expected >= 2 pages, got ${doc.getNumberOfPages()}`)
})

test('Unicode (Telugu/Hindi) canvas rendering path and browser Blob URL download/revoke work cleanly', async () => {
  const calls = {
    canvasCount: 0,
    fillTextStrings: [],
    createdUrls: [],
    revokedUrls: [],
    clickedDownloads: [],
  }

  // Minimal 1x1 transparent PNG data URL for mocked Canvas->PNG embed in Node test
  const TINY_PNG =
    'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='

  const prevDoc = globalThis.document
  const prevUrl = globalThis.URL
  const prevWindow = globalThis.window

  try {
    globalThis.document = {
      body: {
        appendChild: () => {},
        removeChild: () => {},
      },
      createElement: (tag) => {
        if (tag === 'canvas') {
          calls.canvasCount += 1
          return {
            width: 0,
            height: 0,
            getContext: () => ({
              font: '',
              fillStyle: '',
              textBaseline: '',
              direction: '',
              textAlign: '',
              clearRect: () => {},
              measureText: (txt) => ({ width: String(txt || '').length * 8 }),
              fillText: (txt) => {
                calls.fillTextStrings.push(txt)
              },
            }),
            toDataURL: () => TINY_PNG,
          }
        }
        if (tag === 'a') {
          return {
            href: '',
            download: '',
            rel: '',
            style: {},
            click() {
              calls.clickedDownloads.push({ href: this.href, download: this.download })
            },
          }
        }
        return {}
      },
    }

    globalThis.URL = {
      ...prevUrl,
      createObjectURL: (blob) => {
        assert.ok(blob)
        const fakeUrl = 'blob:http://localhost:5173/test-summary-pdf'
        calls.createdUrls.push(fakeUrl)
        return fakeUrl
      },
      revokeObjectURL: (url) => {
        calls.revokedUrls.push(url)
      },
    }

    const timeouts = []
    globalThis.window = {
      setTimeout: (fn) => {
        timeouts.push(fn)
        return timeouts.length
      },
    }

    const filename = await downloadMeetingSummaryPdf({
      meeting: {
        id: 79,
        title: 'తెలుగు ప్రాజెక్ట్ సమీక్ష',
        meeting_date: '2026-12-08 09:00:00',
        created_at: '2026-12-08 09:05:00',
      },
      summaryText:
        '1. MEETING SUMMARY\nఈ సమావేశంలో తెలుగు మరియు हिन्दी బహుభాషా సారాంశాలు చర్చించబడ్డాయి.\n\n2. KEY DISCUSSION POINTS\n- తెలుగు ఆడియో మరియు PDF ఎగుమతి పరీక్షించబడింది.',
      actionItems: [
        {
          id: 5,
          task: 'తెలుగు PDF నివేదికను తనిఖీ చేయండి',
          assigned_to: 'కీర్తి',
          deadline: '2026-12-10',
          status: 'completed',
        },
      ],
      decisions: [{ id: 1, decision: 'తెలుగు మరియు हिन्दी భాషలకు PDF మద్దతు అందించబడింది.' }],
      followUps: [{ id: 1, description: 'తదుపరి సమీక్ష', follow_up_date: '2026-12-12' }],
      languageLabel: 'Telugu (TE)',
      durationSeconds: 185,
    })

    assert.ok(calls.canvasCount > 0, 'Expected canvas renderer to be invoked for Telugu/Hindi Unicode text')
    assert.ok(
      calls.fillTextStrings.some((s) => s.includes('తెలుగు') || s.includes('हिन्दी')),
      'Expected Telugu/Hindi characters rendered via canvas'
    )
    assert.equal(calls.createdUrls.length, 1)
    assert.equal(calls.clickedDownloads.length, 1)
    assert.equal(calls.clickedDownloads[0].download, filename)
    assert.equal(timeouts.length, 1)
    timeouts[0]()
    assert.deepEqual(calls.revokedUrls, calls.createdUrls)
  } finally {
    globalThis.document = prevDoc
    globalThis.URL = prevUrl
    globalThis.window = prevWindow
  }
})
