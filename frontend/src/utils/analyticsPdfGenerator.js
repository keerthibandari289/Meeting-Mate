import { jsPDF } from 'jspdf'
import { translateRuntime } from '../i18n/index.js'
import {
  formatLocalizedDateTime,
  formatLocalizedNumber,
  getLocalizedWeekdayLabels,
} from '../i18n/formatters.js'
import { formatDurationSeconds } from './meetingUtils.js'

const PAGE_WIDTH = 210
const PAGE_HEIGHT = 297
const MARGIN_X = 16
const TOP_MARGIN = 18
const BOTTOM_MARGIN = 18
const CONTENT_WIDTH = PAGE_WIDTH - MARGIN_X * 2
const MAX_CONTENT_Y = PAGE_HEIGHT - BOTTOM_MARGIN

const WINANSI_SAFE_RE = /^[\u0009\u000A\u000D\u0020-\u007E\u00A0-\u00FF]*$/
const RTL_CHAR_RE = /[\u0590-\u08FF\uFB1D-\uFDFD\uFE70-\uFEFC]/

const COLORS = {
  brandNavy: [15, 23, 42],
  brandIndigo: [79, 70, 229],
  brandCyan: [6, 182, 212],
  brandRose: [244, 63, 94],
  textBody: [30, 41, 59],
  textMuted: [100, 116, 139],
  surfaceLight: [248, 250, 252],
  surfaceAlt: [241, 245, 249],
  border: [226, 232, 240],
  white: [255, 255, 255],
}

export function buildAnalyticsPdfFilename(dateValue = new Date()) {
  const dt = dateValue instanceof Date ? dateValue : new Date()
  const yyyy = String(dt.getFullYear())
  const mm = String(dt.getMonth() + 1).padStart(2, '0')
  const dd = String(dt.getDate()).padStart(2, '0')
  return `Meeting_Mate_Analytics_Report_${yyyy}-${mm}-${dd}.pdf`
}

function needsCanvasText(text) {
  return typeof text === 'string' && text.length > 0 && !WINANSI_SAFE_RE.test(text)
}

function canUseCanvas() {
  return typeof document !== 'undefined' && typeof document.createElement === 'function'
}

function sanitizeWinAnsi(text) {
  return String(text || '')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201C\u201D]/g, '"')
    .replace(/[\u2013\u2014]/g, '-')
    .replace(/\u2022/g, '*')
    .replace(/[^\u0009\u000A\u000D\u0020-\u007E\u00A0-\u00FF]/g, '?')
}

function measureUnicodeLines(text, maxWidthMm, fontSizePt, fontWeight = 'normal') {
  const scale = 3.2
  const fontSizePx = Math.round(fontSizePt * 0.352778 * scale * 1.15)
  const lineHeightPx = Math.round(fontSizePx * 1.48)
  const lineHeightMm = lineHeightPx / scale
  const maxWidthPx = Math.max(40, Math.floor(maxWidthMm * scale))
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  const fontSpec = `${fontWeight === 'bold' ? '700' : '400'} ${fontSizePx}px "Nirmala UI", "Noto Sans Telugu", "Noto Sans Devanagari", "Segoe UI", Arial, sans-serif`
  ctx.font = fontSpec

  const words = String(text || '').split(/(\s+)/).filter(Boolean)
  const lines = []
  let curr = ''
  for (const w of words) {
    const cand = curr + w
    if (ctx.measureText(cand).width <= maxWidthPx || !curr.trim()) {
      curr = cand
    } else {
      lines.push(curr.trimEnd())
      curr = w.trimStart()
    }
  }
  if (curr.trim()) lines.push(curr.trimEnd())
  return {
    lines: lines.length ? lines : [''],
    lineHeightPx,
    lineHeightMm,
    fontSpec,
    scale,
    canvasWidthPx: Math.ceil(maxWidthMm * scale),
  }
}

function drawBrandMark(doc, x, y, sizeMm = 11) {
  doc.setFillColor(...COLORS.brandIndigo)
  doc.roundedRect(x, y, sizeMm, sizeMm, 2.5, 2.5, 'F')
  doc.setFillColor(...COLORS.brandCyan)
  doc.roundedRect(x + sizeMm * 0.55, y + sizeMm * 0.55, sizeMm * 0.45, sizeMm * 0.45, 1.4, 1.4, 'F')
  doc.setFillColor(...COLORS.white)
  const barW = sizeMm * 0.1
  ;[0.28, 0.54, 0.38, 0.58, 0.26].forEach((ratio, idx) => {
    const h = sizeMm * ratio
    doc.roundedRect(x + sizeMm * 0.2 + idx * (barW + sizeMm * 0.055), y + sizeMm * 0.5 - h / 2, barW, h, 0.3, 0.3, 'F')
  })
  doc.setFillColor(...COLORS.brandRose)
  doc.circle(x + sizeMm - 0.6, y + 0.6, 1.3, 'F')
}

export function buildAnalyticsReportPdfDocument({
  analytics,
  filters = {},
  granularity = 'daily',
  uiLanguage = 'en',
  t = translateRuntime,
  generatedAt = new Date(),
}) {
  if (!analytics || !analytics.meetings) {
    throw new Error('Analytics data is required to generate PDF report.')
  }

  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4', compress: true })
  const generatedLabel = formatLocalizedDateTime(generatedAt, uiLanguage, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })

  doc.setProperties({
    title: t('analytics.pdf.reportTitle'),
    subject: t('analytics.title'),
    creator: t('common.appName'),
  })

  let cursorY = TOP_MARGIN

  const getBlock = (text, maxWidth, fontSizePt = 9.5, fontWeight = 'normal') => {
    const safeText = String(text ?? '')
    const isRtl = RTL_CHAR_RE.test(safeText)
    if (needsCanvasText(safeText) && canUseCanvas()) {
      const meta = measureUnicodeLines(safeText, maxWidth, fontSizePt, fontWeight)
      return { mode: 'canvas', ...meta, isRtl }
    }
    const pdfText = needsCanvasText(safeText) ? sanitizeWinAnsi(safeText) : safeText
    doc.setFont('helvetica', fontWeight)
    doc.setFontSize(fontSizePt)
    const lines = doc.splitTextToSize(pdfText || ' ', maxWidth)
    const lineHeightMm = fontSizePt * 0.352778 * 1.42
    return {
      mode: 'vector',
      lines: lines.length ? lines : [''],
      lineHeightMm,
      fontSizePt,
      fontWeight,
    }
  }

  const drawBlock = (block, x, y, color = COLORS.textBody) => {
    if (block.mode === 'vector') {
      doc.setFont('helvetica', block.fontWeight)
      doc.setFontSize(block.fontSizePt)
      doc.setTextColor(...color)
      const baseline = block.fontSizePt * 0.352778 * 0.85
      block.lines.forEach((line, idx) => {
        if (line) doc.text(line, x, y + idx * block.lineHeightMm + baseline)
      })
      return
    }
    const heightPx = Math.max(block.lineHeightPx, block.lines.length * block.lineHeightPx + 4)
    const canvas = document.createElement('canvas')
    canvas.width = block.canvasWidthPx
    canvas.height = heightPx
    const ctx = canvas.getContext('2d')
    ctx.font = block.fontSpec
    ctx.fillStyle = `rgb(${color[0]}, ${color[1]}, ${color[2]})`
    ctx.textBaseline = 'middle'
    ctx.direction = block.isRtl ? 'rtl' : 'ltr'
    ctx.textAlign = block.isRtl ? 'right' : 'left'
    const drawX = block.isRtl ? canvas.width - 2 : 0
    block.lines.forEach((line, idx) => {
      if (line) ctx.fillText(line, drawX, idx * block.lineHeightPx + block.lineHeightPx / 2)
    })
    doc.addImage(canvas.toDataURL('image/png'), 'PNG', x, y, block.canvasWidthPx / block.scale, heightPx / block.scale)
  }

  const ensureSpace = (neededMm) => {
    if (cursorY + neededMm > MAX_CONTENT_Y) {
      doc.addPage()
      cursorY = TOP_MARGIN
    }
  }

  const drawHeading = (title) => {
    ensureSpace(14)
    cursorY += 2
    doc.setFillColor(...COLORS.brandIndigo)
    doc.roundedRect(MARGIN_X, cursorY + 0.6, 1.8, 5.2, 0.8, 0.8, 'F')
    const b = getBlock(title, CONTENT_WIDTH - 5, 11.5, 'bold')
    drawBlock(b, MARGIN_X + 4.5, cursorY, COLORS.brandNavy)
    cursorY += Math.max(6.8, b.lines.length * b.lineHeightMm) + 1.5
    doc.setDrawColor(...COLORS.border)
    doc.setLineWidth(0.25)
    doc.line(MARGIN_X, cursorY, PAGE_WIDTH - MARGIN_X, cursorY)
    cursorY += 3.5
  }

  const drawTable = (headers, rows, colWidths) => {
    const padX = 2.6
    const padY = 2.1
    const drawHeader = () => {
      const hBlocks = headers.map((h, i) => getBlock(h, colWidths[i] - padX * 2, 8.8, 'bold'))
      const rowH = Math.max(...hBlocks.map((b) => b.lines.length * b.lineHeightMm), 4.5) + padY * 2
      ensureSpace(rowH + 8)
      doc.setFillColor(...COLORS.brandNavy)
      doc.rect(MARGIN_X, cursorY, CONTENT_WIDTH, rowH, 'F')
      let cx = MARGIN_X
      hBlocks.forEach((b, i) => {
        drawBlock(b, cx + padX, cursorY + padY, COLORS.white)
        cx += colWidths[i]
      })
      cursorY += rowH
    }

    drawHeader()
    rows.forEach((cells, rIdx) => {
      const cBlocks = cells.map((c, i) => getBlock(c, colWidths[i] - padX * 2, 8.8, 'normal'))
      const rowH = Math.max(...cBlocks.map((b) => b.lines.length * b.lineHeightMm), 4.5) + padY * 2
      if (cursorY + rowH > MAX_CONTENT_Y) {
        doc.addPage()
        cursorY = TOP_MARGIN
        drawHeader()
      }
      if (rIdx % 2 === 1) {
        doc.setFillColor(...COLORS.surfaceLight)
        doc.rect(MARGIN_X, cursorY, CONTENT_WIDTH, rowH, 'F')
      }
      doc.setDrawColor(...COLORS.border)
      doc.setLineWidth(0.2)
      doc.rect(MARGIN_X, cursorY, CONTENT_WIDTH, rowH, 'S')
      let cx = MARGIN_X
      cBlocks.forEach((b, i) => {
        if (i > 0) doc.line(cx, cursorY, cx, cursorY + rowH)
        drawBlock(b, cx + padX, cursorY + padY, COLORS.textBody)
        cx += colWidths[i]
      })
      cursorY += rowH
    })
    cursorY += 4
  }

  // Banner
  const headerH = 22
  doc.setFillColor(...COLORS.brandNavy)
  doc.roundedRect(MARGIN_X, cursorY, CONTENT_WIDTH, headerH, 3, 3, 'F')
  drawBrandMark(doc, MARGIN_X + 5, cursorY + 5.5, 11)
  drawBlock(getBlock(t('analytics.pdf.reportTitle'), 112, 13, 'bold'), MARGIN_X + 19, cursorY + 4.8, COLORS.white)
  drawBlock(getBlock(`${t('analytics.pdf.generatedOn')}: ${generatedLabel}`, 112, 8.3, 'normal'), MARGIN_X + 19, cursorY + 12.6, [165, 243, 252])
  cursorY += headerH + 5

  // Filter summary box
  const filterParts = []
  if (filters.startDate || filters.endDate) {
    filterParts.push(`${filters.startDate || '...'} -> ${filters.endDate || '...'}`)
  } else {
    filterParts.push(t('analytics.pdf.filterAllTime'))
  }
  if (filters.status) filterParts.push(`${t('analytics.filters.status')}: ${filters.status}`)
  if (filters.search) filterParts.push(`"${filters.search}"`)

  const filterLine = `${t('analytics.pdf.appliedFilters')}: ${filterParts.join(' | ')}`
  const fBlock = getBlock(filterLine, CONTENT_WIDTH - 8, 8.8, 'normal')
  const fH = fBlock.lines.length * fBlock.lineHeightMm + 6
  doc.setFillColor(...COLORS.surfaceAlt)
  doc.roundedRect(MARGIN_X, cursorY, CONTENT_WIDTH, fH, 2, 2, 'F')
  drawBlock(fBlock, MARGIN_X + 4, cursorY + 3, COLORS.textBody)
  cursorY += fH + 5

  const { meetings = {}, action_items: actions = {}, decisions = {}, follow_ups: followUps = {}, insights = {} } = analytics
  const n = (v) => formatLocalizedNumber(Number(v) || 0, uiLanguage)

  // 1. Overview Summary
  drawHeading(t('analytics.pdf.sectionOverview'))
  drawTable(
    [t('analytics.pdf.colMetric'), t('analytics.pdf.colValue')],
    [
      [t('analytics.cards.totalMeetings'), n(meetings.total)],
      [t('analytics.cards.completedMeetings'), n(meetings.completed)],
      [t('analytics.cards.processingMeetings'), n(meetings.processing)],
      [t('analytics.cards.failedMeetings'), n(meetings.failed)],
      [t('analytics.cards.totalActionItems'), n(actions.total)],
      [t('analytics.cards.completedActionItems'), n(actions.completed)],
      [t('analytics.cards.pendingActionItems'), n(actions.pending)],
      [t('analytics.insights.totalDecisions'), n(decisions.total)],
      [t('analytics.insights.totalFollowUps'), n(followUps.total)],
    ],
    [115, CONTENT_WIDTH - 115]
  )

  // 2. Duration Statistics
  drawHeading(t('analytics.pdf.sectionDuration'))
  drawTable(
    [t('analytics.pdf.colMetric'), t('analytics.pdf.colValue')],
    [
      [t('analytics.duration.totalLabel'), formatDurationSeconds(meetings.total_duration_seconds, t, uiLanguage)],
      [t('analytics.duration.averageLabel'), formatDurationSeconds(meetings.average_duration_seconds, t, uiLanguage)],
      [
        t('analytics.duration.longestLabel'),
        meetings.longest_meeting
          ? `${meetings.longest_meeting.title} (${formatDurationSeconds(meetings.longest_meeting.duration_seconds, t, uiLanguage)})`
          : t('common.notAvailable'),
      ],
      [
        t('analytics.duration.shortestLabel'),
        meetings.shortest_meeting
          ? `${meetings.shortest_meeting.title} (${formatDurationSeconds(meetings.shortest_meeting.duration_seconds, t, uiLanguage)})`
          : t('common.notAvailable'),
      ],
    ],
    [72, CONTENT_WIDTH - 72]
  )

  // 3. Action-Item Statistics
  drawHeading(t('analytics.pdf.sectionActions'))
  drawTable(
    [t('analytics.pdf.colMetric'), t('analytics.pdf.colValue')],
    [
      [t('analytics.actions.completed'), n(actions.completed)],
      [t('analytics.actions.inProgress'), n(actions.in_progress)],
      [t('analytics.actions.pending'), n(actions.pending)],
      [t('analytics.actions.overdue'), n(actions.overdue)],
      [t('analytics.actions.completionRate'), `${n(actions.completion_percentage)}%`],
    ],
    [115, CONTENT_WIDTH - 115]
  )

  // 4. Meeting Trends
  const trendsSeries =
    granularity === 'weekly'
      ? analytics.weekly_trends
      : granularity === 'monthly'
        ? analytics.monthly_trends
        : analytics.daily_trends
  if (Array.isArray(trendsSeries) && trendsSeries.length > 0) {
    drawHeading(t('analytics.pdf.sectionTrends'))
    drawTable(
      [
        t('analytics.pdf.colPeriod'),
        t('analytics.pdf.colTotal'),
        t('analytics.pdf.colCompleted'),
        t('analytics.pdf.colProcessing'),
        t('analytics.pdf.colFailed'),
      ],
      trendsSeries.slice(0, 24).map((pt) => [
        pt.period,
        n(pt.count),
        n(pt.completed),
        n(pt.processing),
        n(pt.failed),
      ]),
      [62, 29, 29, 29, 29]
    )
  }

  // 5. Meeting Insights
  drawHeading(t('analytics.pdf.sectionInsights'))
  const mondayFirstWeekdays = (() => {
    const sunFirst = getLocalizedWeekdayLabels(uiLanguage, 'long')
    return sunFirst.length === 7 ? [...sunFirst.slice(1), sunFirst[0]] : []
  })()
  const weekdayLabel =
    insights.busiest_weekday && mondayFirstWeekdays[insights.busiest_weekday.weekday]
      ? `${mondayFirstWeekdays[insights.busiest_weekday.weekday]} (${n(insights.busiest_weekday.count)})`
      : t('common.notAvailable')

  drawTable(
    [t('analytics.pdf.colMetric'), t('analytics.pdf.colValue')],
    [
      [
        t('analytics.insights.busiestDay'),
        insights.busiest_day ? `${insights.busiest_day.date} (${n(insights.busiest_day.count)})` : t('common.notAvailable'),
      ],
      [t('analytics.insights.busiestWeekday'), weekdayLabel],
      [
        t('analytics.insights.mostActivePeriod'),
        insights.most_active_period ? `${insights.most_active_period.period} (${n(insights.most_active_period.count)})` : t('common.notAvailable'),
      ],
      [t('analytics.insights.completionRate'), `${n(insights.action_completion_percentage)}%`],
    ],
    [88, CONTENT_WIDTH - 88]
  )

  const totalPages = doc.getNumberOfPages()
  for (let p = 1; p <= totalPages; p += 1) {
    doc.setPage(p)
    doc.setDrawColor(...COLORS.border)
    doc.setLineWidth(0.2)
    doc.line(MARGIN_X, PAGE_HEIGHT - 12.5, PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 12.5)
    doc.setFont('helvetica', 'normal')
    doc.setFontSize(8)
    doc.setTextColor(...COLORS.textMuted)
    doc.text(t('common.appName'), MARGIN_X, PAGE_HEIGHT - 8)
    doc.text(`${p} / ${totalPages}`, PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 8, { align: 'right' })
  }

  return doc
}

export function downloadAnalyticsReportPdf(options) {
  const doc = buildAnalyticsReportPdfDocument(options)
  const filename = buildAnalyticsPdfFilename(options?.generatedAt)
  if (typeof window !== 'undefined' && typeof URL?.createObjectURL === 'function') {
    const blob = doc.output('blob')
    const blobUrl = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = blobUrl
    link.download = filename
    link.style.display = 'none'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    setTimeout(() => URL.revokeObjectURL(blobUrl), 1500)
  } else {
    doc.save(filename)
  }
  return filename
}
