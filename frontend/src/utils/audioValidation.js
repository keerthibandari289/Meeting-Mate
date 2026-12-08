import { translateRuntime } from '../i18n'
import { formatLocalizedFileSize } from '../i18n/formatters'

// Matches backend/app/uploads.py MAX_UPLOAD_BYTES
export const MAX_UPLOAD_BYTES = 1_000_000_000

// Matches backend/app/audio_formats.py SUPPORTED_AUDIO_FORMATS
export const SUPPORTED_AUDIO_FORMATS = {
  '.wav': 'WAV',
  '.mp3': 'MP3',
  '.m4a': 'M4A',
  '.mp4': 'MP4',
  '.flac': 'FLAC',
  '.ogg': 'OGG',
  '.webm': 'WEBM',
  '.mpeg': 'MPEG',
  '.mpga': 'MPGA',
}

export const SUPPORTED_AUDIO_EXTENSIONS = Object.keys(SUPPORTED_AUDIO_FORMATS)
export const AUDIO_ACCEPT_ATTRIBUTE = `${SUPPORTED_AUDIO_EXTENSIONS.join(',')},audio/*`

const DISALLOWED_MIME_PREFIXES = ['text/', 'image/', 'font/']
const DISALLOWED_MIME_EXACT = new Set([
  'application/pdf',
  'application/json',
  'application/zip',
  'application/x-msdownload',
])

export function getAudioExtension(filename = '') {
  const clean = String(filename).trim()
  const dotIdx = clean.lastIndexOf('.')
  if (dotIdx <= 0) return ''
  return clean.slice(dotIdx).toLowerCase()
}

export function getAudioFormatLabel(filename = '') {
  const ext = getAudioExtension(filename)
  return SUPPORTED_AUDIO_FORMATS[ext] || null
}

export function stripAudioExtension(filename = '') {
  const clean = String(filename).trim()
  const dotIdx = clean.lastIndexOf('.')
  if (dotIdx <= 0) return clean
  return clean.slice(0, dotIdx)
}

export function formatFileSize(bytes, locale) {
  return formatLocalizedFileSize(bytes, locale)
}

function matchesHeaderBytes(bytes, expectedAscii, offset = 0) {
  if (bytes.length < offset + expectedAscii.length) return false
  for (let i = 0; i < expectedAscii.length; i += 1) {
    if (bytes[offset + i] !== expectedAscii.charCodeAt(i)) return false
  }
  return true
}

/**
 * Mirrors backend/app/audio_formats.py validate_audio_signature using only the first 12 bytes.
 */
export function validateAudioHeaderBytes(audioFormat, headerBytes) {
  const bytes = headerBytes instanceof Uint8Array ? headerBytes : new Uint8Array(headerBytes || [])

  switch (audioFormat) {
    case 'WAV':
      return (
        bytes.length >= 12 &&
        matchesHeaderBytes(bytes, 'RIFF', 0) &&
        matchesHeaderBytes(bytes, 'WAVE', 8)
      )
    case 'FLAC':
      return matchesHeaderBytes(bytes, 'fLaC', 0)
    case 'OGG':
      return matchesHeaderBytes(bytes, 'OggS', 0)
    case 'WEBM':
      return (
        bytes.length >= 4 &&
        bytes[0] === 0x1a &&
        bytes[1] === 0x45 &&
        bytes[2] === 0xdf &&
        bytes[3] === 0xa3
      )
    case 'M4A':
    case 'MP4':
      return bytes.length >= 8 && matchesHeaderBytes(bytes, 'ftyp', 4)
    case 'MP3':
    case 'MPEG':
    case 'MPGA':
      return (
        matchesHeaderBytes(bytes, 'ID3', 0) ||
        (bytes.length >= 2 && bytes[0] === 0xff && (bytes[1] & 0xe0) === 0xe0)
      )
    default:
      return false
  }
}

/**
 * Validates size, extension, non-audio MIME type, and file header signature before upload.
 */
export async function validateAudioFile(file, t = translateRuntime, locale) {
  if (!file) {
    return { valid: false, format: null, error: t('upload.validation.selectFile') }
  }

  const ext = getAudioExtension(file.name)
  const format = SUPPORTED_AUDIO_FORMATS[ext]
  if (!format) {
    return {
      valid: false,
      format: null,
      error: t('upload.validation.unsupportedFormat', { ext: ext || t('common.unknown') }),
    }
  }

  const mime = String(file.type || '').toLowerCase().trim()
  if (
    mime &&
    (DISALLOWED_MIME_EXACT.has(mime) ||
      DISALLOWED_MIME_PREFIXES.some((prefix) => mime.startsWith(prefix)))
  ) {
    return {
      valid: false,
      format: null,
      error: t('upload.validation.invalidMimeType', { mime }),
    }
  }

  if (typeof file.size !== 'number' || file.size <= 0) {
    return {
      valid: false,
      format: null,
      error: t('upload.validation.emptyFile'),
    }
  }

  if (file.size > MAX_UPLOAD_BYTES) {
    return {
      valid: false,
      format: null,
      error: t('upload.validation.exceedsLimit', { size: formatFileSize(file.size, locale) }),
    }
  }

  // Read only the first 12 bytes to avoid buffering large files into RAM.
  if (typeof file.slice === 'function') {
    try {
      const headerBuffer = await file.slice(0, 12).arrayBuffer()
      if (!validateAudioHeaderBytes(format, new Uint8Array(headerBuffer))) {
        return {
          valid: false,
          format: null,
          error: t('upload.validation.invalidHeader', { format }),
        }
      }
    } catch {
      // Allow upload to proceed if browser blocks slice() in exotic environments; backend re-validates.
    }
  }

  return { valid: true, format, error: null }
}
