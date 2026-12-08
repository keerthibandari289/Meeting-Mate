import { jsPDF } from 'jspdf'
import { translateRuntime } from '../i18n/index.js'
import { formatLocalizedNumber } from '../i18n/formatters.js'
import { stripMarkdownToPlainText } from './markdownParser.js'
import {
  formatDurationSeconds,
  formatMeetingDate,
  getActionStatusMeta,
  parseStructuredSummary,
  resolveLanguageName,
} from './meetingUtils.js'

const PAGE_WIDTH = 210
const PAGE_HEIGHT = 297
const MARGIN_X = 16
const TOP_MARGIN = 18
const BOTTOM_MARGIN = 18
const CONTENT_WIDTH = PAGE_WIDTH - MARGIN_X * 2
const MAX_CONTENT_Y = PAGE_HEIGHT - BOTTOM_MARGIN

// Standard WinAnsi covers ASCII + Latin-1 supplement cleanly; anything outside needs Canvas/HarfBuzz
const WINANSI_SAFE_RE = /^[\u0009\u000A\u000D\u0020-\u007E\u00A0-\u00FF]*$/
const RTL_CHAR_RE = /[\u0590-\u08FF\uFB1D-\uFDFD\uFE70-\uFEFC]/

const COLORS = {
  brandNavy: [15, 23, 42],
  brandIndigo: [79, 70, 229],
  brandViolet: [124, 58, 237],
  brandCyan: [6, 182, 212],
  brandRose: [244, 63, 94],
  textDark: [15, 23, 42],
  textBody: [30, 41, 59],
  textMuted: [100, 116, 139],
  surfaceLight: [248, 250, 252],
  surfaceAlt: [241, 245, 249],
  border: [226, 232, 240],
  white: [255, 255, 255],
}

export function sanitizeFilenameSegment(rawTitle, fallback = 'Meeting') {
  if (typeof rawTitle !== 'string') return fallback
  const cleaned = rawTitle
    .replace(/[\u0000-\u001f<>:"/\\|?*]+/g, ' ')
    .replace(/\s+/g, '_')
    .replace(/^_+|_+$/g, '')
    .replace(/\.+$/g, '')
  if (!cleaned) return fallback
  return cleaned.slice(0, 64).replace(/_+$/g, '') || fallback
}

function extractDatePart(rawDate) {
  if (typeof rawDate === 'string') {
    const match = rawDate.trim().match(/^(\d{4}-\d{2}-\d{2})/)
    if (match) return match[1]
  }
  const now = new Date()
  const yyyy = String(now.getFullYear())
  const mm = String(now.getMonth() + 1).padStart(2, '0')
  const dd = String(now.getDate()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}`
}

export function buildSummaryPdfFilename(meeting) {
  const titlePart = sanitizeFilenameSegment(
    meeting?.title,
    meeting?.id ? `Meeting_${meeting.id}` : 'Meeting'
  )
  const datePart = extractDatePart(meeting?.meeting_date || meeting?.created_at)
  return `Meeting_Mate_${titlePart}_${datePart}.pdf`
}

function needsCanvasTextRendering(text) {
  if (typeof text !== 'string' || !text) return false
  return !WINANSI_SAFE_RE.test(text)
}

function canUseCanvasRendering() {
  return typeof document !== 'undefined' && typeof document.createElement === 'function'
}

function rgbCss(rgb) {
  return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`
}

function wrapCanvasParagraphs(ctx, text, maxWidthPx) {
  const paragraphs = String(text || '').split(/\r?\n/)
  const lines = []

  for (const para of paragraphs) {
    if (!para.trim()) {
      lines.push('')
      continue
    }
    const words = para.split(/(\s+)/).filter((part) => part.length > 0)
    let currentLine = ''

    for (const token of words) {
      const candidate = currentLine + token
      if (ctx.measureText(candidate).width <= maxWidthPx || !currentLine.trim()) {
        if (ctx.measureText(candidate).width > maxWidthPx && !currentLine.trim()) {
          // Break very long tokens cleanly by characters
          let slice = ''
          for (const ch of token) {
            if (ctx.measureText(slice + ch).width > maxWidthPx && slice) {
              lines.push(slice.trimEnd())
              slice = ch
            } else {
              slice += ch
            }
          }
          currentLine = slice
        } else {
          currentLine = candidate
        }
      } else {
        lines.push(currentLine.trimEnd())
        currentLine = token.trimStart()
      }
    }

    if (currentLine.trim()) {
      lines.push(currentLine.trimEnd())
    }
  }

  return lines.length > 0 ? lines : ['']
}

function measureUnicodeLines(text, maxWidthMm, fontSizePt, fontWeight = 'normal') {
  const scale = 3.2 // px per mm * retina clarity
  const fontSizePx = Math.round(fontSizePt * 0.352778 * scale * 1.15)
  const lineHeightPx = Math.round(fontSizePx * 1.48)
  const lineHeightMm = lineHeightPx / scale
  const maxWidthPx = Math.max(40, Math.floor(maxWidthMm * scale))

  const probe = document.createElement('canvas')
  const ctx = probe.getContext('2d')
  const fontFamily = '"Nirmala UI", "Noto Sans Telugu", "Noto Sans Devanagari", "Segoe UI", Arial, sans-serif'
  const fontSpec = `${fontWeight === 'bold' ? '700' : '400'} ${fontSizePx}px ${fontFamily}`
  ctx.font = fontSpec

  const wrappedLines = wrapCanvasParagraphs(ctx, text, maxWidthPx)
  return {
    lines: wrappedLines,
    lineHeightPx,
    lineHeightMm,
    fontSizePx,
    fontSpec,
    scale,
    canvasWidthPx: Math.ceil(maxWidthMm * scale),
  }
}

function renderUnicodeLinesChunk(meta, chunkLines, textColor, isRtl = false) {
  const heightPx = Math.max(meta.lineHeightPx, chunkLines.length * meta.lineHeightPx + 4)
  const canvas = document.createElement('canvas')
  canvas.width = meta.canvasWidthPx
  canvas.height = heightPx
  const ctx = canvas.getContext('2d')

  ctx.clearRect(0, 0, canvas.width, canvas.height)
  ctx.font = meta.fontSpec
  ctx.fillStyle = rgbCss(textColor)
  ctx.textBaseline = 'middle'
  ctx.direction = isRtl ? 'rtl' : 'ltr'
  ctx.textAlign = isRtl ? 'right' : 'left'

  const drawX = isRtl ? canvas.width - 2 : 0
  chunkLines.forEach((lineText, idx) => {
    const centerY = idx * meta.lineHeightPx + meta.lineHeightPx / 2
    if (lineText) {
      ctx.fillText(lineText, drawX, centerY)
    }
  })

  return {
    dataUrl: canvas.toDataURL('image/png'),
    widthMm: meta.canvasWidthPx / meta.scale,
    heightMm: heightPx / meta.scale,
  }
}

function sanitizeWinAnsiFallback(text) {
  return String(text || '')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201C\u201D]/g, '"')
    .replace(/[\u2013\u2014]/g, '-')
    .replace(/\u2022/g, '*')
    .replace(/[^\u0009\u000A\u000D\u0020-\u007E\u00A0-\u00FF]/g, '?')
}

function drawBrandLogoMark(doc, x, y, sizeMm = 11) {
  // Indigo badge
  doc.setFillColor(...COLORS.brandIndigo)
  doc.roundedRect(x, y, sizeMm, sizeMm, 2.5, 2.5, 'F')

  // Subtle cyan accent stripe on bottom-right corner
  doc.setFillColor(...COLORS.brandCyan)
  doc.roundedRect(x + sizeMm * 0.55, y + sizeMm * 0.55, sizeMm * 0.45, sizeMm * 0.45, 1.4, 1.4, 'F')
  doc.setFillColor(...COLORS.brandIndigo)
  doc.rect(x + sizeMm * 0.55, y + sizeMm * 0.55, sizeMm * 0.2, sizeMm * 0.2, 'F')

  // Waveform bars in white
  doc.setFillColor(...COLORS.white)
  const barW = sizeMm * 0.1
  const barHeights = [0.28, 0.54, 0.38, 0.58, 0.26]
  const startX = x + sizeMm * 0.2
  const centerY = y + sizeMm * 0.5
  barHeights.forEach((ratio, idx) => {
    const h = sizeMm * ratio
    const bx = startX + idx * (barW + sizeMm * 0.055)
    doc.roundedRect(bx, centerY - h / 2, barW, h, 0.3, 0.3, 'F')
  })

  // Coral accent dot top-right
  doc.setFillColor(...COLORS.brandRose)
  doc.circle(x + sizeMm - 0.6, y + 0.6, 1.3, 'F')
}

export function buildMeetingSummaryPdfDocument({
  meeting,
  summaryText,
  parsedSummary: providedParsed = null,
  actionItems = [],
  decisions = [],
  followUps = [],
  languageLabel = '',
  durationLabel = '',
  uiLanguage = 'en',
  t = translateRuntime,
}) {
  if (!meeting || typeof summaryText !== 'string' || !summaryText.trim()) {
    throw new Error(t('meetingDetails.pdf.missingSummaryError'))
  }

  const parsed = providedParsed || parseStructuredSummary(summaryText)
  const overviewText = stripMarkdownToPlainText(parsed.overview || summaryText.trim())
  const fullSummaryText = stripMarkdownToPlainText(parsed.raw || summaryText.trim())
  const keyPoints = (Array.isArray(parsed.keyPoints) ? parsed.keyPoints : [])
    .map((pt) => stripMarkdownToPlainText(pt))
    .filter(Boolean)

  const doc = new jsPDF({
    orientation: 'portrait',
    unit: 'mm',
    format: 'a4',
    compress: true,
  })

  doc.setProperties({
    title: `${t('common.appName')} - ${meeting.title || ''}`,
    subject: t('meetingDetails.summaryTitle'),
    creator: t('common.appName'),
  })

  let cursorY = TOP_MARGIN

  const ensureSpace = (neededMm) => {
    if (cursorY + neededMm > MAX_CONTENT_Y) {
      doc.addPage()
      cursorY = TOP_MARGIN
      return true
    }
    return false
  }

  const getWrappedBlock = (text, maxWidthMm, fontSizePt, fontWeight = 'normal') => {
    const str = String(text || '')
    if (needsCanvasTextRendering(str) && canUseCanvasRendering()) {
      const meta = measureUnicodeLines(str, maxWidthMm, fontSizePt, fontWeight)
      return {
        mode: 'canvas',
        meta,
        lines: meta.lines,
        lineHeightMm: meta.lineHeightMm,
        isRtl: RTL_CHAR_RE.test(str),
      }
    }
    doc.setFont('helvetica', fontWeight === 'bold' ? 'bold' : 'normal')
    doc.setFontSize(fontSizePt)
    const safeStr = canUseCanvasRendering() ? str : sanitizeWinAnsiFallback(str)
    const lines = doc.splitTextToSize(safeStr, maxWidthMm)
    const lineHeightMm = fontSizePt * 0.352778 * 1.42
    return {
      mode: 'vector',
      lines,
      fontSizePt,
      fontWeight: fontWeight === 'bold' ? 'bold' : 'normal',
      lineHeightMm,
    }
  }

  const drawTextBlockAt = (block, x, y, textColor = COLORS.textBody) => {
    if (!block || !block.lines.length) return
    if (block.mode === 'canvas') {
      const rendered = renderUnicodeLinesChunk(block.meta, block.lines, textColor, block.isRtl)
      doc.addImage(rendered.dataUrl, 'PNG', x, y, rendered.widthMm, rendered.heightMm)
      return
    }
    doc.setFont('helvetica', block.fontWeight)
    doc.setFontSize(block.fontSizePt)
    doc.setTextColor(...textColor)
    const baselineOffset = block.fontSizePt * 0.352778 * 0.85
    block.lines.forEach((line, idx) => {
      if (line) {
        doc.text(line, x, y + baselineOffset + idx * block.lineHeightMm)
      }
    })
  }

  const drawPaginatedText = (text, { x = MARGIN_X, maxWidth = CONTENT_WIDTH, fontSize = 10, fontWeight = 'normal', color = COLORS.textBody } = {}) => {
    const block = getWrappedBlock(text, maxWidth, fontSize, fontWeight)
    if (block.mode === 'vector') {
      doc.setFont('helvetica', block.fontWeight)
      doc.setFontSize(block.fontSizePt)
      doc.setTextColor(...color)
      const baselineOffset = block.fontSizePt * 0.352778 * 0.85
      for (const line of block.lines) {
        ensureSpace(block.lineHeightMm)
        if (line) {
          doc.text(line, x, cursorY + baselineOffset)
        }
        cursorY += block.lineHeightMm
      }
      return
    }

    // Canvas mode: paginate safely across lines without cutting a line across page boundaries
    let index = 0
    while (index < block.lines.length) {
      const remainingMm = MAX_CONTENT_Y - cursorY
      let linesFit = Math.floor(remainingMm / block.lineHeightMm)
      if (linesFit < 1) {
        doc.addPage()
        cursorY = TOP_MARGIN
        linesFit = Math.floor((MAX_CONTENT_Y - cursorY) / block.lineHeightMm)
      }
      const chunk = block.lines.slice(index, index + Math.max(1, linesFit))
      const rendered = renderUnicodeLinesChunk(block.meta, chunk, color, block.isRtl)
      doc.addImage(rendered.dataUrl, 'PNG', x, cursorY, rendered.widthMm, rendered.heightMm)
      cursorY += chunk.length * block.lineHeightMm
      index += chunk.length
    }
  }

  const drawSectionHeading = (title) => {
    ensureSpace(14)
    cursorY += 2
    doc.setFillColor(...COLORS.brandIndigo)
    doc.roundedRect(MARGIN_X, cursorY + 0.6, 1.8, 5.2, 0.8, 0.8, 'F')

    const headingBlock = getWrappedBlock(title, CONTENT_WIDTH - 5, 11.5, 'bold')
    drawTextBlockAt(headingBlock, MARGIN_X + 4.5, cursorY, COLORS.brandNavy)
    cursorY += Math.max(6.8, headingBlock.lines.length * headingBlock.lineHeightMm) + 1.5

    doc.setDrawColor(...COLORS.border)
    doc.setLineWidth(0.25)
    doc.line(MARGIN_X, cursorY, PAGE_WIDTH - MARGIN_X, cursorY)
    cursorY += 3.5
  }

  const drawTable = (headers, rows, colWidths) => {
    const cellPadX = 2.6
    const cellPadY = 2.2

    const drawHeaderRow = () => {
      const headerBlocks = headers.map((text, idx) =>
        getWrappedBlock(text, colWidths[idx] - cellPadX * 2, 8.8, 'bold')
      )
      const headerRowHeight =
        Math.max(...headerBlocks.map((b) => b.lines.length * b.lineHeightMm), 4.5) + cellPadY * 2

      ensureSpace(headerRowHeight + 8)
      doc.setFillColor(...COLORS.brandNavy)
      doc.rect(MARGIN_X, cursorY, CONTENT_WIDTH, headerRowHeight, 'F')

      let colX = MARGIN_X
      headerBlocks.forEach((block, idx) => {
        drawTextBlockAt(block, colX + cellPadX, cursorY + cellPadY, COLORS.white)
        colX += colWidths[idx]
      })
      cursorY += headerRowHeight
    }

    drawHeaderRow()

    rows.forEach((rowCells, rowIndex) => {
      const cellBlocks = rowCells.map((cellText, idx) =>
        getWrappedBlock(cellText, colWidths[idx] - cellPadX * 2, 8.8, 'normal')
      )
      const rowHeight =
        Math.max(...cellBlocks.map((b) => b.lines.length * b.lineHeightMm), 4.5) + cellPadY * 2

      if (cursorY + rowHeight > MAX_CONTENT_Y) {
        doc.addPage()
        cursorY = TOP_MARGIN
        drawHeaderRow()
      }

      if (rowIndex % 2 === 1) {
        doc.setFillColor(...COLORS.surfaceLight)
        doc.rect(MARGIN_X, cursorY, CONTENT_WIDTH, rowHeight, 'F')
      }

      doc.setDrawColor(...COLORS.border)
      doc.setLineWidth(0.2)
      doc.rect(MARGIN_X, cursorY, CONTENT_WIDTH, rowHeight, 'S')

      let colX = MARGIN_X
      cellBlocks.forEach((block, idx) => {
        if (idx > 0) {
          doc.line(colX, cursorY, colX, cursorY + rowHeight)
        }
        drawTextBlockAt(block, colX + cellPadX, cursorY + cellPadY, COLORS.textBody)
        colX += colWidths[idx]
      })
      cursorY += rowHeight
    })

    cursorY += 4
  }

  // 1. Header Banner (Meeting Mate Logo + App Name)
  const headerH = 22
  doc.setFillColor(...COLORS.brandNavy)
  doc.roundedRect(MARGIN_X, cursorY, CONTENT_WIDTH, headerH, 3, 3, 'F')
  drawBrandLogoMark(doc, MARGIN_X + 5, cursorY + 5.5, 11)

  const appNameBlock = getWrappedBlock(t('common.appName'), 95, 14, 'bold')
  drawTextBlockAt(appNameBlock, MARGIN_X + 19, cursorY + 4.8, COLORS.white)

  const subtitleBlock = getWrappedBlock(t('meetingDetails.pdf.documentSubtitle'), 110, 8.5, 'normal')
  drawTextBlockAt(subtitleBlock, MARGIN_X + 19, cursorY + 12.4, [165, 243, 252])

  const exportedDateText = formatMeetingDate(new Date().toISOString(), uiLanguage, t)
  const dateBadgeText = `${t('meetingDetails.pdf.exportedOn')}: ${exportedDateText}`
  const dateBadgeBlock = getWrappedBlock(dateBadgeText, 62, 7.8, 'normal')
  drawTextBlockAt(dateBadgeBlock, MARGIN_X + CONTENT_WIDTH - 64, cursorY + 8, [203, 213, 225])

  cursorY += headerH + 6

  // 2. Meeting Title
  const titleText = meeting.title || t('common.meetingNumber', { id: meeting.id || '' })
  drawPaginatedText(titleText, {
    fontSize: 16,
    fontWeight: 'bold',
    color: COLORS.brandNavy,
  })
  cursorY += 3

  // 3–5. Metadata Card (only existing values included)
  const metaItems = []
  if (meeting.meeting_date) {
    metaItems.push({
      label: t('meetingDetails.meetingDate'),
      value: formatMeetingDate(meeting.meeting_date, uiLanguage, t),
    })
  }
  if (meeting.created_at) {
    metaItems.push({
      label: t('meetingDetails.createdAt'),
      value: formatMeetingDate(meeting.created_at, uiLanguage, t),
    })
  }
  if (durationLabel) {
    metaItems.push({
      label: t('meetingDetails.pdf.durationLabel'),
      value: durationLabel,
    })
  }
  if (languageLabel) {
    metaItems.push({
      label: t('meetingDetails.pdf.languageLabel'),
      value: languageLabel,
    })
  }

  if (metaItems.length > 0) {
    const halfWidth = (CONTENT_WIDTH - 4) / 2
    const rows = []
    for (let i = 0; i < metaItems.length; i += 2) {
      rows.push(metaItems.slice(i, i + 2))
    }

    rows.forEach((pair) => {
      const cellData = pair.map((item) => ({
        labelBlock: getWrappedBlock(item.label.toUpperCase(), halfWidth - 6, 7.5, 'bold'),
        valueBlock: getWrappedBlock(item.value, halfWidth - 6, 9.5, 'bold'),
      }))
      const boxHeight =
        Math.max(
          ...cellData.map(
            (c) =>
              c.labelBlock.lines.length * c.labelBlock.lineHeightMm +
              c.valueBlock.lines.length * c.valueBlock.lineHeightMm +
              6.5
          )
        )
      ensureSpace(boxHeight + 2)

      cellData.forEach((cell, idx) => {
        const bx = MARGIN_X + idx * (halfWidth + 4)
        doc.setFillColor(...COLORS.surfaceLight)
        doc.setDrawColor(...COLORS.border)
        doc.roundedRect(bx, cursorY, halfWidth, boxHeight, 2, 2, 'FD')
        drawTextBlockAt(cell.labelBlock, bx + 3, cursorY + 2.5, COLORS.textMuted)
        const valY = cursorY + 2.8 + cell.labelBlock.lines.length * cell.labelBlock.lineHeightMm
        drawTextBlockAt(cell.valueBlock, bx + 3, valY, COLORS.textDark)
      })
      cursorY += boxHeight + 3
    })

    cursorY += 3
  }

  // 6. AI-Generated Meeting Overview
  drawSectionHeading(t('meetingDetails.pdf.overviewHeading'))
  drawPaginatedText(overviewText, { fontSize: 10, color: COLORS.textBody })
  cursorY += 4

  // 7. Complete Meeting Summary (only if it has content beyond overview)
  if (fullSummaryText && fullSummaryText !== overviewText) {
    drawSectionHeading(t('meetingDetails.pdf.fullSummaryHeading'))
    drawPaginatedText(fullSummaryText, { fontSize: 9.6, color: COLORS.textBody })
    cursorY += 4
  }

  // 8. Key Discussion Points
  if (keyPoints.length > 0) {
    drawSectionHeading(t('meetingDetails.keyPointsTitle'))
    keyPoints.forEach((point) => {
      const pointBlock = getWrappedBlock(point, CONTENT_WIDTH - 7, 9.8, 'normal')
      ensureSpace(Math.max(6, pointBlock.lines.length * pointBlock.lineHeightMm))
      doc.setFillColor(...COLORS.brandCyan)
      doc.circle(MARGIN_X + 2.2, cursorY + 2.1, 1, 'F')
      drawPaginatedText(point, {
        x: MARGIN_X + 5.5,
        maxWidth: CONTENT_WIDTH - 5.5,
        fontSize: 9.8,
        color: COLORS.textBody,
      })
      cursorY += 1.6
    })
    cursorY += 3
  }

  // 9 & 10. Extracted Action Items with Assigned Persons & Deadlines
  if (Array.isArray(actionItems) && actionItems.length > 0) {
    drawSectionHeading(t('meetingDetails.actionItemsTitle'))
    const headers = [
      t('meetingDetails.pdf.colTask'),
      t('meetingDetails.pdf.colAssignee'),
      t('meetingDetails.pdf.colDeadline'),
      t('meetingDetails.pdf.colStatus'),
    ]
    const rows = actionItems.map((item) => [
      stripMarkdownToPlainText(item.task) || '-',
      item.assigned_to || t('meetingDetails.unassigned'),
      item.deadline || t('meetingDetails.noDeadline'),
      getActionStatusMeta(item.status, t).label,
    ])
    drawTable(headers, rows, [82, 36, 32, 28])
  }

  // 11. Important Decisions
  if (Array.isArray(decisions) && decisions.length > 0) {
    drawSectionHeading(t('meetingDetails.decisionsTitle'))
    const headers = ['#', t('meetingDetails.pdf.colDecision')]
    const rows = decisions.map((item, idx) => [
      formatLocalizedNumber(idx + 1, uiLanguage),
      stripMarkdownToPlainText(item.decision) || '-',
    ])
    drawTable(headers, rows, [14, CONTENT_WIDTH - 14])
  }

  // 12. Follow-Up Items & Deadlines (only included when follow-ups exist)
  if (Array.isArray(followUps) && followUps.length > 0) {
    drawSectionHeading(t('meetingDetails.followUpsTitle'))
    const headers = [
      t('meetingDetails.pdf.colFollowUp'),
      t('meetingDetails.pdf.colDeadline'),
    ]
    const rows = followUps.map((item) => [
      stripMarkdownToPlainText(item.description) || '-',
      item.follow_up_date || t('meetingDetails.noDateSpecified'),
    ])
    drawTable(headers, rows, [CONTENT_WIDTH - 46, 46])
  }

  // Page numbers & clean running footer on every page
  const totalPages = doc.getNumberOfPages()
  for (let pageNum = 1; pageNum <= totalPages; pageNum += 1) {
    doc.setPage(pageNum)
    const footerY = PAGE_HEIGHT - 12
    doc.setDrawColor(...COLORS.border)
    doc.setLineWidth(0.25)
    doc.line(MARGIN_X, footerY - 3, PAGE_WIDTH - MARGIN_X, footerY - 3)

    const leftFooter = getWrappedBlock(t('common.appName'), 70, 8, 'normal')
    drawTextBlockAt(leftFooter, MARGIN_X, footerY - 1.5, COLORS.textMuted)

    const pageLabel = t('meetingDetails.pdf.pageOf', {
      current: formatLocalizedNumber(pageNum, uiLanguage),
      total: formatLocalizedNumber(totalPages, uiLanguage),
    })
    if (needsCanvasTextRendering(pageLabel) && canUseCanvasRendering()) {
      const rightMeta = measureUnicodeLines(pageLabel, 48, 8, 'normal')
      const rightImg = renderUnicodeLinesChunk(rightMeta, rightMeta.lines, COLORS.textMuted, true)
      doc.addImage(
        rightImg.dataUrl,
        'PNG',
        PAGE_WIDTH - MARGIN_X - rightImg.widthMm,
        footerY - 1.5,
        rightImg.widthMm,
        rightImg.heightMm
      )
    } else {
      doc.setFont('helvetica', 'normal')
      doc.setFontSize(8)
      doc.setTextColor(...COLORS.textMuted)
      const safeLabel = canUseCanvasRendering() ? pageLabel : sanitizeWinAnsiFallback(pageLabel)
      doc.text(safeLabel, PAGE_WIDTH - MARGIN_X, footerY + 1.2, { align: 'right' })
    }
  }

  return doc
}

export async function downloadMeetingSummaryPdf({
  meeting,
  summaryText,
  parsedSummary = null,
  actionItems = [],
  decisions = [],
  followUps = [],
  languageLabel = '',
  durationSeconds = null,
  uiLanguage = 'en',
  t = translateRuntime,
}) {
  const durationLabel = formatDurationSeconds(durationSeconds, t, uiLanguage) || ''
  const doc = buildMeetingSummaryPdfDocument({
    meeting,
    summaryText,
    parsedSummary,
    actionItems,
    decisions,
    followUps,
    languageLabel,
    durationLabel,
    uiLanguage,
    t,
  })

  const filename = buildSummaryPdfFilename(meeting)
  const blob = doc.output('blob')
  const blobUrl = URL.createObjectURL(blob)

  try {
    const anchor = document.createElement('a')
    anchor.href = blobUrl
    anchor.download = filename
    anchor.rel = 'noopener'
    anchor.style.display = 'none'
    document.body.appendChild(anchor)
    anchor.click()
    document.body.removeChild(anchor)
  } finally {
    window.setTimeout(() => {
      URL.revokeObjectURL(blobUrl)
    }, 1500)
  }

  return filename
}
