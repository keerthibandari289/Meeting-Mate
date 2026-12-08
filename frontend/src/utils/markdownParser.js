const BR_TAG_RE = /<br\s*\/?>/gi
const BACKSLASH_ESCAPE_RE = /\\([\\`*_{}[\]()#+\-.!|>~])/g
const HEADING_RE = /^\s{0,3}(#{1,6})\s+(.+?)\s*#*$/
const HR_RE = /^\s{0,3}(?:([-*_])\s*){3,}$/
const BLOCKQUOTE_RE = /^\s{0,3}>\s?(.*)$/
const FENCE_RE = /^\s{0,3}```([^\s`]*)\s*$/
const UNORDERED_ITEM_RE = /^(\s*)(?:[-*+•]|\\-)\s+(.*)$/
const ORDERED_ITEM_RE = /^(\s*)(\d+)[.)]\s+(.*)$/
const TABLE_SEP_CELL_RE = /^:?-{2,}:?$/
const SAFE_URL_PROTOCOLS = new Set(['http:', 'https:', 'mailto:'])

export function isSafeLinkUrl(rawUrl) {
  if (typeof rawUrl !== 'string') return false
  const stripped = rawUrl.replace(/[\u0000-\u001f\u007f\s]+/g, '').trim()
  if (!stripped) return false
  if (stripped.startsWith('/') && !stripped.startsWith('//')) {
    return true
  }
  if (stripped.startsWith('#')) {
    return true
  }
  const match = /^([a-zA-Z][a-zA-Z0-9+.-]*):/.exec(stripped)
  if (!match) {
    return !stripped.includes(':')
  }
  return SAFE_URL_PROTOCOLS.has(`${match[1].toLowerCase()}:`)
}

export function normalizeMarkdownInput(rawText) {
  if (rawText === null || rawText === undefined) return ''
  return String(rawText)
    .replace(/\r\n?/g, '\n')
    .replace(/\\n(?=[A-Za-z0-9#*\->|])/g, '\n')
    .replace(BR_TAG_RE, '\n')
}

export function unescapeMarkdownPunctuation(text) {
  if (typeof text !== 'string' || !text.includes('\\')) return text || ''
  return text.replace(BACKSLASH_ESCAPE_RE, '$1')
}

function splitTableRowCells(line) {
  let trimmed = line.trim()
  if (trimmed.startsWith('|')) trimmed = trimmed.slice(1)
  if (trimmed.endsWith('|') && !trimmed.endsWith('\\|')) trimmed = trimmed.slice(0, -1)

  const cells = []
  let current = ''
  for (let i = 0; i < trimmed.length; i += 1) {
    const ch = trimmed[i]
    if (ch === '\\' && i + 1 < trimmed.length && trimmed[i + 1] === '|') {
      current += '|'
      i += 1
    } else if (ch === '|') {
      cells.push(current.trim())
      current = ''
    } else {
      current += ch
    }
  }
  cells.push(current.trim())
  return cells
}

function parseTableSeparator(line) {
  if (!line || !line.includes('|')) return null
  const cells = splitTableRowCells(line)
  if (cells.length === 0) return null
  const alignments = []
  for (const cell of cells) {
    const cleaned = cell.trim()
    if (!TABLE_SEP_CELL_RE.test(cleaned)) {
      return null
    }
    const leftColon = cleaned.startsWith(':')
    const rightColon = cleaned.endsWith(':')
    if (leftColon && rightColon) alignments.push('center')
    else if (rightColon) alignments.push('right')
    else alignments.push('left')
  }
  return alignments
}

function isTableHeaderStart(lines, idx) {
  if (idx + 1 >= lines.length) return false
  const headerLine = lines[idx]
  const sepLine = lines[idx + 1]
  if (!headerLine || !headerLine.includes('|')) return false
  const alignments = parseTableSeparator(sepLine)
  if (!alignments) return false
  const headers = splitTableRowCells(headerLine)
  return headers.length >= 1 && alignments.length >= 1
}

function isBlockBoundary(lines, idx) {
  const line = lines[idx]
  if (!line || !line.trim()) return true
  if (FENCE_RE.test(line)) return true
  if (HEADING_RE.test(line)) return true
  if (HR_RE.test(line)) return true
  if (BLOCKQUOTE_RE.test(line)) return true
  if (UNORDERED_ITEM_RE.test(line)) return true
  if (ORDERED_ITEM_RE.test(line)) return true
  if (isTableHeaderStart(lines, idx)) return true
  return false
}

/**
 * Parse raw Markdown/HTML-escaped LLM text into a safe block-level AST.
 * Raw HTML (other than normalized line breaks handled safely as break tokens) is never interpreted.
 */
export function parseMarkdownBlocks(rawText) {
  const normalized = normalizeMarkdownInput(rawText)
  if (!normalized.trim()) return []

  const lines = normalized.split('\n')
  const blocks = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]

    if (!line.trim()) {
      i += 1
      continue
    }

    // 1. Fenced code block
    const fenceMatch = FENCE_RE.exec(line)
    if (fenceMatch) {
      const lang = fenceMatch[1] || ''
      const codeLines = []
      i += 1
      while (i < lines.length && !/^\s{0,3}```\s*$/.test(lines[i])) {
        codeLines.push(lines[i])
        i += 1
      }
      if (i < lines.length) i += 1
      blocks.push({ type: 'codeblock', lang, code: codeLines.join('\n') })
      continue
    }

    // 2. ATX Heading
    const headingMatch = HEADING_RE.exec(line)
    if (headingMatch) {
      blocks.push({
        type: 'heading',
        level: headingMatch[1].length,
        text: headingMatch[2].trim(),
      })
      i += 1
      continue
    }

    // 3. Horizontal rule
    if (HR_RE.test(line)) {
      blocks.push({ type: 'hr' })
      i += 1
      continue
    }

    // 4. Table
    if (isTableHeaderStart(lines, i)) {
      // Preserve any <br> tags inside raw line cells before line splitting by re-checking original segment?
      // Normalized <br> inside table cells becomes \n which breaks single-line rows only if raw had <br>.
      const alignments = parseTableSeparator(lines[i + 1])
      const headers = splitTableRowCells(lines[i])
      const colCount = Math.max(headers.length, alignments.length)
      const normalizedHeaders = Array.from({ length: colCount }, (_, c) => headers[c] ?? '')
      const normalizedAlignments = Array.from({ length: colCount }, (_, c) => alignments[c] ?? 'left')
      i += 2

      const rows = []
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        const rowCells = splitTableRowCells(lines[i])
        rows.push(Array.from({ length: colCount }, (_, c) => rowCells[c] ?? ''))
        i += 1
      }
      blocks.push({
        type: 'table',
        headers: normalizedHeaders,
        alignments: normalizedAlignments,
        rows,
      })
      continue
    }

    // 5. Blockquote
    const bqMatch = BLOCKQUOTE_RE.exec(line)
    if (bqMatch) {
      const quoteLines = []
      while (i < lines.length) {
        const m = BLOCKQUOTE_RE.exec(lines[i])
        if (!m) break
        quoteLines.push(m[1])
        i += 1
      }
      blocks.push({
        type: 'blockquote',
        children: parseMarkdownBlocks(quoteLines.join('\n')),
      })
      continue
    }

    // 6. Unordered or Ordered List
    const ulMatch = UNORDERED_ITEM_RE.exec(line)
    const olMatch = ORDERED_ITEM_RE.exec(line)
    if (ulMatch || olMatch) {
      const ordered = Boolean(olMatch)
      const startNum = ordered ? Number(olMatch[2]) || 1 : 1
      const items = []

      while (i < lines.length) {
        const currUl = UNORDERED_ITEM_RE.exec(lines[i])
        const currOl = ORDERED_ITEM_RE.exec(lines[i])
        if (ordered && currOl) {
          items.push([currOl[3].trim()])
          i += 1
          continue
        }
        if (!ordered && currUl) {
          items.push([currUl[2].trim()])
          i += 1
          continue
        }
        // Continuation indented text belongs to the active list item
        if (items.length > 0 && lines[i].trim() && /^\s{2,}/.test(lines[i]) && !isBlockBoundary(lines, i)) {
          items[items.length - 1].push(lines[i].trim())
          i += 1
          continue
        }
        break
      }

      blocks.push({
        type: 'list',
        ordered,
        start: startNum,
        items: items.map((parts) => parts.join('\n')),
      })
      continue
    }

    // 7. Paragraph (preserve soft line breaks inside a paragraph block)
    const paraLines = [line.trimEnd()]
    i += 1
    while (i < lines.length && lines[i].trim() && !isBlockBoundary(lines, i)) {
      paraLines.push(lines[i].trimEnd())
      i += 1
    }
    blocks.push({
      type: 'paragraph',
      lines: paraLines.map((l) => l.trim()),
    })
  }

  return blocks
}

/**
 * Normalize table-cell friendly text (keeps <br> as newline sentinel inside cell, not breaking table rows).
 */
export function parseTableBlocksPreservingBr(rawText) {
  if (rawText === null || rawText === undefined) return []
  const pre = String(rawText)
    .replace(/\r\n?/g, '\n')
    .replace(BR_TAG_RE, (match, offset, full) => {
      // Inside a Markdown table line (contains pipe on this line), keep a safe placeholder so row stays intact
      const lineStart = full.lastIndexOf('\n', offset) + 1
      const lineEndIdx = full.indexOf('\n', offset)
      const lineSlice = full.slice(lineStart, lineEndIdx === -1 ? full.length : lineEndIdx)
      return lineSlice.includes('|') ? '\u2424' : '\n'
    })
  const blocks = parseMarkdownBlocks(pre)
  return blocks.map((block) => {
    if (block.type !== 'table') return block
    return {
      ...block,
      headers: block.headers.map((h) => h.replace(/\u2424/g, '\n')),
      rows: block.rows.map((r) => r.map((c) => c.replace(/\u2424/g, '\n'))),
    }
  })
}

function findMatchingClosing(text, startIdx, openDelimiter) {
  const delimLen = openDelimiter.length
  let i = startIdx + delimLen
  while (i <= text.length - delimLen) {
    if (text[i] === '\\' && i + 1 < text.length) {
      i += 2
      continue
    }
    if (text[i] === '`') {
      const endTick = text.indexOf('`', i + 1)
      if (endTick !== -1) {
        i = endTick + 1
        continue
      }
    }
    if (text.startsWith(openDelimiter, i)) {
      // Ensure closing delimiter is not preceded solely by whitespace
      if (i > startIdx + delimLen && !/\s/.test(text[i - 1])) {
        return i
      }
    }
    i += 1
  }
  return -1
}

/**
 * Tokenize inline Markdown formatting safely without regex catastrophic backtracking.
 */
export function parseInlineTokens(rawText, depth = 0) {
  if (typeof rawText !== 'string' || !rawText) return []
  if (depth >= 6) {
    return [{ type: 'text', text: unescapeMarkdownPunctuation(rawText) }]
  }

  const tokens = []
  let textBuf = ''
  let i = 0

  const flushText = () => {
    if (textBuf) {
      tokens.push({ type: 'text', text: textBuf })
      textBuf = ''
    }
  }

  while (i < rawText.length) {
    const ch = rawText[i]

    // Line break from normalized table cell or explicit newline
    if (ch === '\n' || ch === '\u2424') {
      flushText()
      tokens.push({ type: 'linebreak' })
      i += 1
      continue
    }

    // Backslash escape (\-, \*, \#, etc.)
    if (ch === '\\' && i + 1 < rawText.length && /[\\`*_{}[\]()#+\-.!|>~]/.test(rawText[i + 1])) {
      textBuf += rawText[i + 1]
      i += 2
      continue
    }

    // Inline code span
    if (ch === '`') {
      const closeIdx = rawText.indexOf('`', i + 1)
      if (closeIdx !== -1) {
        flushText()
        tokens.push({ type: 'code', text: rawText.slice(i + 1, closeIdx) })
        i = closeIdx + 1
        continue
      }
    }

    // Safe Markdown link: [label](url)
    if (ch === '[') {
      const closeBracket = rawText.indexOf(']', i + 1)
      if (closeBracket !== -1 && rawText[closeBracket + 1] === '(') {
        const closeParen = rawText.indexOf(')', closeBracket + 2)
        if (closeParen !== -1) {
          const label = rawText.slice(i + 1, closeBracket)
          const rawUrl = rawText.slice(closeBracket + 2, closeParen).trim()
          const href = rawUrl.split(/\s+/)[0]
          flushText()
          if (isSafeLinkUrl(href)) {
            tokens.push({
              type: 'link',
              href,
              children: parseInlineTokens(label, depth + 1),
            })
          } else {
            tokens.push({ type: 'text', text: unescapeMarkdownPunctuation(label) })
          }
          i = closeParen + 1
          continue
        }
      }
    }

    // Bold + Italic (*** or ___)
    if (
      (rawText.startsWith('***', i) || rawText.startsWith('___', i)) &&
      i + 3 < rawText.length &&
      !/\s/.test(rawText[i + 3])
    ) {
      const delim = rawText.slice(i, i + 3)
      const closeIdx = findMatchingClosing(rawText, i, delim)
      if (closeIdx !== -1) {
        flushText()
        tokens.push({
          type: 'bolditalic',
          children: parseInlineTokens(rawText.slice(i + 3, closeIdx), depth + 1),
        })
        i = closeIdx + 3
        continue
      }
    }

    // Bold (** or __)
    if (
      (rawText.startsWith('**', i) || rawText.startsWith('__', i)) &&
      i + 2 < rawText.length &&
      !/\s/.test(rawText[i + 2])
    ) {
      const delim = rawText.slice(i, i + 2)
      const closeIdx = findMatchingClosing(rawText, i, delim)
      if (closeIdx !== -1) {
        flushText()
        tokens.push({
          type: 'bold',
          children: parseInlineTokens(rawText.slice(i + 2, closeIdx), depth + 1),
        })
        i = closeIdx + 2
        continue
      }
    }

    // Strikethrough (~~)
    if (
      rawText.startsWith('~~', i) &&
      i + 2 < rawText.length &&
      !/\s/.test(rawText[i + 2])
    ) {
      const closeIdx = findMatchingClosing(rawText, i, '~~')
      if (closeIdx !== -1) {
        flushText()
        tokens.push({
          type: 'strike',
          children: parseInlineTokens(rawText.slice(i + 2, closeIdx), depth + 1),
        })
        i = closeIdx + 2
        continue
      }
    }

    // Italic (* or word-boundary _)
    if (ch === '*' || ch === '_') {
      const prevChar = i > 0 ? rawText[i - 1] : ''
      const nextChar = i + 1 < rawText.length ? rawText[i + 1] : ''
      const canOpen =
        nextChar &&
        !/\s/.test(nextChar) &&
        (ch === '*' || !/[A-Za-z0-9]/.test(prevChar))
      if (canOpen) {
        const closeIdx = findMatchingClosing(rawText, i, ch)
        const afterClose = closeIdx !== -1 && closeIdx + 1 < rawText.length ? rawText[closeIdx + 1] : ''
        const validBoundary = ch === '*' || !/[A-Za-z0-9]/.test(afterClose)
        if (closeIdx !== -1 && validBoundary) {
          flushText()
          tokens.push({
            type: 'italic',
            children: parseInlineTokens(rawText.slice(i + 1, closeIdx), depth + 1),
          })
          i = closeIdx + 1
          continue
        }
      }
    }

    textBuf += ch
    i += 1
  }

  flushText()
  return tokens
}

function tokensToPlainString(tokens) {
  return tokens
    .map((tok) => {
      if (tok.type === 'text' || tok.type === 'code') return tok.text
      if (tok.type === 'linebreak') return ' '
      if (Array.isArray(tok.children)) return tokensToPlainString(tok.children)
      return ''
    })
    .join('')
}

/**
 * Convert Markdown / escaped AI output into clean, readable plain text (e.g., for previews or PDF paragraphs).
 */
export function stripMarkdownToPlainText(rawText) {
  if (typeof rawText !== 'string' || !rawText.trim()) return ''
  const blocks = parseTableBlocksPreservingBr(rawText)
  if (blocks.length === 0) {
    return tokensToPlainString(parseInlineTokens(normalizeMarkdownInput(rawText))).trim()
  }

  const out = []
  for (const block of blocks) {
    if (block.type === 'heading') {
      out.push(tokensToPlainString(parseInlineTokens(block.text)).trim())
    } else if (block.type === 'paragraph') {
      out.push(
        block.lines
          .map((l) => tokensToPlainString(parseInlineTokens(l)).trim())
          .filter(Boolean)
          .join('\n'),
      )
    } else if (block.type === 'list') {
      block.items.forEach((item, idx) => {
        const cleanItem = item
          .split('\n')
          .map((l) => tokensToPlainString(parseInlineTokens(l)).trim())
          .filter(Boolean)
          .join(' ')
        const prefix = block.ordered ? `${block.start + idx}. ` : '• '
        if (cleanItem) out.push(`${prefix}${cleanItem}`)
      })
    } else if (block.type === 'table') {
      if (block.headers.some((h) => h.trim())) {
        out.push(
          block.headers
            .map((h) => tokensToPlainString(parseInlineTokens(h)).trim())
            .join(' | '),
        )
      }
      for (const row of block.rows) {
        out.push(
          row
            .map((c) => tokensToPlainString(parseInlineTokens(c)).replace(/\s+/g, ' ').trim())
            .filter(Boolean)
            .join(' — '),
        )
      }
    } else if (block.type === 'blockquote') {
      const inner = block.children
        .map((child) => (child.type === 'paragraph' ? child.lines.join(' ') : ''))
        .join(' ')
      if (inner.trim()) {
        out.push(tokensToPlainString(parseInlineTokens(inner)).trim())
      }
    } else if (block.type === 'codeblock') {
      if (block.code.trim()) out.push(block.code.trim())
    }
  }

  return out.filter(Boolean).join('\n\n')
}
