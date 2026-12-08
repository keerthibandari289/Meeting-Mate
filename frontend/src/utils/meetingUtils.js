import { translateRuntime } from '../i18n/index.js'
import { formatLocalizedDateTime, formatLocalizedDuration } from '../i18n/formatters.js'
import { stripMarkdownToPlainText } from './markdownParser.js'

const SECTION_HEADER_RE =
  /^\s*(?:#+\s*)?(?:\*\*)?\d*\.?\s*([A-Z][A-Z\s\-/&]+?)(?:\*\*)?\s*:?\s*$/
const BULLET_PREFIX_RE = /^\s*(?:[-*•]+|\\-|\d+[.)])\s*/
const EMPTY_POINT_VALUES = new Set([
  'none',
  'none identified',
  'no key discussion points',
  'no discussion points',
  'n/a',
])

export function formatMeetingDate(value, locale, t = translateRuntime) {
  if (!value) return t('common.dateUnavailable')
  const normalized = String(value).trim().replace(' ', 'T')
  const parsed = new Date(normalized.endsWith('Z') ? normalized : `${normalized}Z`)
  if (Number.isNaN(parsed.getTime())) {
    return String(value)
  }
  return formatLocalizedDateTime(parsed, locale, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function getMeetingStatusMeta(status, t = translateRuntime) {
  switch (status) {
    case 'completed':
      return { label: t('meetingDetails.status.completed'), tone: 'green' }
    case 'processing':
      return { label: t('meetingDetails.status.processing'), tone: 'blue' }
    case 'failed':
      return { label: t('meetingDetails.status.failed'), tone: 'red' }
    default:
      return { label: status || t('meetingDetails.status.unknown'), tone: 'slate' }
  }
}

export function getActionStatusMeta(status, t = translateRuntime) {
  switch (status) {
    case 'completed':
      return { label: t('meetingDetails.actionStatus.completed'), tone: 'green' }
    case 'in progress':
      return { label: t('meetingDetails.actionStatus.inProgress'), tone: 'amber' }
    case 'pending':
      return { label: t('meetingDetails.actionStatus.pending'), tone: 'slate' }
    default:
      return { label: status || t('meetingDetails.actionStatus.pending'), tone: 'slate' }
  }
}

/**
 * Matches backend multilingual_service.extract_key_discussion_points behavior.
 */
export function extractKeyDiscussionPoints(summaryText) {
  if (typeof summaryText !== 'string' || !summaryText.trim()) {
    return []
  }

  const lines = summaryText.splitlines ? summaryText.splitlines() : summaryText.split(/\r?\n/)
  let inKeyPoints = false
  const points = []

  for (const line of lines) {
    const stripped = line.trim()
    if (!stripped) continue

    const headerMatch = SECTION_HEADER_RE.exec(stripped)
    if (headerMatch) {
      const headerName = headerMatch[1].trim().toUpperCase()
      if (headerName.includes('KEY DISCUSSION POINT') || headerName.includes('DISCUSSION POINT')) {
        inKeyPoints = true
        continue
      }
      if (inKeyPoints) {
        break
      }
    }

    if (inKeyPoints) {
      const cleaned = stripped.replace(BULLET_PREFIX_RE, '').trim()
      if (cleaned && !EMPTY_POINT_VALUES.has(cleaned.toLowerCase().replace(/\.$/, ''))) {
        points.push(cleaned)
      }
    }
  }

  return points
}

export function getSummaryPreview(summaryText, maxLength = 140) {
  if (typeof summaryText !== 'string' || !summaryText.trim()) return ''
  const withoutHeader = summaryText.replace(
    /^\s*(?:#+\s*)?(?:\*\*)?\d*\.?\s*MEETING SUMMARY(?:\*\*)?\s*:?\s*/i,
    '',
  )
  const singleLine = stripMarkdownToPlainText(withoutHeader).replace(/\s+/g, ' ').trim()
  if (singleLine.length <= maxLength) return singleLine
  return `${singleLine.slice(0, maxLength).trimEnd()}...`
}

export function resolveLanguageName(code, languages = []) {
  if (!code) return null
  const normalized = String(code).trim().toLowerCase()
  const match = languages.find((lang) => lang.code === normalized)
  return match ? `${match.name} (${normalized.toUpperCase()})` : normalized.toUpperCase()
}

export function formatDurationSeconds(seconds, t = translateRuntime, locale) {
  return formatLocalizedDuration(seconds, locale, t)
}

// Ordered pipeline stages emitted by backend/app/meeting_processor.py
export const BACKEND_PIPELINE_STAGES = [
  { key: 'queued', labelKey: 'meetingDetails.pipeline.stages.queued' },
  { key: 'validating', labelKey: 'meetingDetails.pipeline.stages.validating' },
  { key: 'decoding', labelKey: 'meetingDetails.pipeline.stages.decoding' },
  { key: 'segmenting', labelKey: 'meetingDetails.pipeline.stages.segmenting' },
  { key: 'transcribing', labelKey: 'meetingDetails.pipeline.stages.transcribing' },
  { key: 'merging', labelKey: 'meetingDetails.pipeline.stages.merging' },
  { key: 'summarizing', labelKey: 'meetingDetails.pipeline.stages.summarizing' },
  { key: 'extracting_actions', labelKey: 'meetingDetails.pipeline.stages.extracting_actions' },
  { key: 'translating', labelKey: 'meetingDetails.pipeline.stages.translating' },
  { key: 'saving', labelKey: 'meetingDetails.pipeline.stages.saving' },
  { key: 'completed', labelKey: 'meetingDetails.pipeline.stages.completed' },
]

export function getProcessingStageLabel(stage, t = translateRuntime) {
  if (!stage) return t('meetingDetails.status.processing')
  if (stage === 'failed') return t('meetingDetails.pipeline.stages.failed')
  const match = BACKEND_PIPELINE_STAGES.find((item) => item.key === stage)
  return match ? t(match.labelKey) : stage.replace(/_/g, ' ')
}

/**
 * Extracts structured overview (1. MEETING SUMMARY) and sections when formatted by meeting_summary.py.
 */
export function parseStructuredSummary(summaryText) {
  if (typeof summaryText !== 'string' || !summaryText.trim()) {
    return { overview: '', keyPoints: [], raw: '' }
  }

  const lines = summaryText.split(/\r?\n/)
  let activeSection = null
  const overviewLines = []

  for (const line of lines) {
    const stripped = line.trim()
    if (!stripped) {
      if (activeSection === 'SUMMARY' && overviewLines.length > 0) {
        overviewLines.push('')
      }
      continue
    }

    const headerMatch = SECTION_HEADER_RE.exec(stripped)
    if (headerMatch) {
      const headerName = headerMatch[1].trim().toUpperCase()
      if (headerName.includes('MEETING SUMMARY') || headerName === 'SUMMARY' || headerName === 'OVERVIEW') {
        activeSection = 'SUMMARY'
      } else {
        activeSection = headerName
      }
      continue
    }

    if (activeSection === 'SUMMARY') {
      overviewLines.push(stripped)
    }
  }

  return {
    overview: overviewLines.join('\n').trim() || summaryText.trim(),
    keyPoints: extractKeyDiscussionPoints(summaryText),
    raw: summaryText.trim(),
  }
}
